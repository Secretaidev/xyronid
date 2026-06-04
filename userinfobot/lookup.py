from __future__ import annotations

from typing import Any

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import Message

from .cache import TTLCache
from .database import MongoStore
from .parser import TargetKind, TargetQuery, parse_text_target


LOOKUP_MEMORY_CACHE: TTLCache[dict[str, Any]] = TTLCache(300, max_size=20000)


def configure_lookup_memory_cache(ttl_seconds: int, max_size: int = 20000) -> None:
    global LOOKUP_MEMORY_CACHE
    LOOKUP_MEMORY_CACHE = TTLCache(ttl_seconds, max_size=max_size)


def lookup_memory_cache_size() -> int:
    return len(LOOKUP_MEMORY_CACHE)


def user_to_profile(user: Any, source: str) -> dict[str, Any]:
    return {
        "id": int(getattr(user, "id")),
        "first_name": getattr(user, "first_name", None),
        "last_name": getattr(user, "last_name", None),
        "username": getattr(user, "username", None),
        "language_code": getattr(user, "language_code", None),
        "is_bot": getattr(user, "is_bot", None),
        "is_premium": getattr(user, "is_premium", None),
        "source": source,
        "confidence": "high",
        "type": "user",
    }


def chat_to_profile(chat: Any, source: str) -> dict[str, Any]:
    return {
        "id": int(getattr(chat, "id")),
        "first_name": getattr(chat, "first_name", None),
        "last_name": getattr(chat, "last_name", None),
        "title": getattr(chat, "title", None),
        "username": getattr(chat, "username", None),
        "type": getattr(chat, "type", None),
        "is_bot": False,
        "is_scam": getattr(chat, "is_scam", None),
        "is_fake": getattr(chat, "is_fake", None),
        "source": source,
        "confidence": "high",
    }


def profile_from_message_target(message: Message) -> dict[str, Any] | None:
    users_shared = getattr(message, "users_shared", None)
    if users_shared and getattr(users_shared, "users", None):
        shared_user = users_shared.users[0]
        return {
            "id": int(shared_user.user_id),
            "first_name": getattr(shared_user, "first_name", None),
            "last_name": getattr(shared_user, "last_name", None),
            "username": getattr(shared_user, "username", None),
            "source": "users_shared",
            "confidence": "high",
            "type": "user",
            "note": "Telegram shared this target through the official user picker.",
        }

    shared = getattr(message, "user_shared", None)
    if shared and getattr(shared, "user_id", None):
        return {
            "id": int(shared.user_id),
            "source": "shared_user",
            "confidence": "medium",
            "type": "user",
            "note": "Telegram shared this user ID from a user-picker button.",
        }

    chat_shared = getattr(message, "chat_shared", None)
    if chat_shared and getattr(chat_shared, "chat_id", None):
        return {
            "id": int(chat_shared.chat_id),
            "title": getattr(chat_shared, "title", None),
            "username": getattr(chat_shared, "username", None),
            "source": "chat_shared",
            "confidence": "high",
            "type": "chat",
            "note": "Telegram shared this chat through the official chat picker.",
        }

    reply = getattr(message, "reply_to_message", None)
    if reply and getattr(reply, "from_user", None):
        return user_to_profile(reply.from_user, "reply")

    forwarded_user = getattr(message, "forward_from", None)
    if forwarded_user:
        return user_to_profile(forwarded_user, "forward")

    origin = getattr(message, "forward_origin", None)
    if origin:
        sender_user = getattr(origin, "sender_user", None)
        if sender_user:
            return user_to_profile(sender_user, "forward_origin")
        sender_name = getattr(origin, "sender_user_name", None)
        if sender_name:
            return {
                "source": "hidden_forward",
                "confidence": "low",
                "type": "user",
                "first_name": sender_name,
                "note": "The sender protected their profile, so Telegram only exposed this display name.",
            }
    return None


class LookupService:
    def __init__(self, bot: Bot, store: MongoStore) -> None:
        self.bot = bot
        self.store = store

    async def resolve_message(self, message: Message, text: str | None = None) -> tuple[dict[str, Any] | None, TargetQuery]:
        query = parse_text_target(text if text is not None else message.text)
        if query.kind is TargetKind.UNKNOWN:
            direct = profile_from_message_target(message)
            if direct:
                await self._remember(direct, f"message:{direct.get('source')}")
                return direct, TargetQuery(TargetKind.REPLY, direct.get("id"), "")
            return None, query
        profile = await self.resolve_query(query)
        return profile, query

    async def resolve_query(self, query: TargetQuery) -> dict[str, Any]:
        if query.kind is TargetKind.USER_ID:
            return await self.by_user_id(int(query.value))
        if query.kind is TargetKind.USERNAME:
            return await self.by_username(str(query.value))
        return {
            "source": "unknown",
            "confidence": "low",
            "note": "Send a numeric ID, @username, t.me link, forwarded message, or reply.",
        }

    async def by_user_id(self, user_id: int) -> dict[str, Any]:
        cache_key = f"id:{user_id}"
        memory_cached = LOOKUP_MEMORY_CACHE.get(cache_key)
        if memory_cached:
            return {**memory_cached, "source": f"{memory_cached.get('source', 'memory')}:memory"}

        cached_lookup = await self.store.get_cached_lookup(cache_key)
        if cached_lookup:
            cached_lookup["source"] = f"{cached_lookup.get('source', 'cache')}:cache"
            LOOKUP_MEMORY_CACHE.set(cache_key, cached_lookup)
            return cached_lookup

        cached_user = await self.store.find_user(user_id)
        if cached_user:
            cached_user["source"] = f"{cached_user.get('source', 'mongo')}:mongo"
            cached_user.setdefault("confidence", "medium")
            await self.store.cache_lookup(cache_key, cached_user)
            LOOKUP_MEMORY_CACHE.set(cache_key, cached_user)
            return cached_user

        try:
            chat = await self.bot.get_chat(user_id)
        except (TelegramBadRequest, TelegramForbiddenError):
            profile = {
                "id": user_id,
                "type": "user",
                "source": "input_id",
                "confidence": "low",
                "note": "Telegram did not expose this profile to the bot yet. The bot will show more once it sees this user in a chat, forward, reply, or direct use.",
            }
            await self.store.cache_lookup(cache_key, profile)
            LOOKUP_MEMORY_CACHE.set(cache_key, profile)
            return profile

        profile = chat_to_profile(chat, "bot_api_get_chat")
        await self._remember(profile, cache_key)
        return profile

    async def by_username(self, username: str) -> dict[str, Any]:
        normalized = username.strip().lstrip("@")
        cache_key = f"username:{normalized.lower()}"
        memory_cached = LOOKUP_MEMORY_CACHE.get(cache_key)
        if memory_cached:
            return {**memory_cached, "source": f"{memory_cached.get('source', 'memory')}:memory"}

        cached_lookup = await self.store.get_cached_lookup(cache_key)
        if cached_lookup:
            cached_lookup["source"] = f"{cached_lookup.get('source', 'cache')}:cache"
            LOOKUP_MEMORY_CACHE.set(cache_key, cached_lookup)
            return cached_lookup

        cached_user = await self.store.find_user_by_username(normalized)
        if cached_user:
            cached_user["source"] = f"{cached_user.get('source', 'mongo')}:mongo"
            cached_user.setdefault("confidence", "medium")
            await self.store.cache_lookup(cache_key, cached_user)
            LOOKUP_MEMORY_CACHE.set(cache_key, cached_user)
            return cached_user

        try:
            chat = await self.bot.get_chat(f"@{normalized}")
        except (TelegramBadRequest, TelegramForbiddenError):
            profile = {
                "username": normalized,
                "type": "user",
                "source": "input_username",
                "confidence": "low",
                "note": "Telegram did not expose this username to the bot. Public usernames and previously seen users resolve better.",
            }
            await self.store.cache_lookup(cache_key, profile)
            LOOKUP_MEMORY_CACHE.set(cache_key, profile)
            return profile

        profile = chat_to_profile(chat, "bot_api_username")
        await self._remember(profile, cache_key)
        return profile

    async def _remember(self, profile: dict[str, Any], cache_key: str) -> None:
        await self.store.remember_profile(profile)
        await self.store.cache_lookup(cache_key, profile)
        LOOKUP_MEMORY_CACHE.set(cache_key, profile)
