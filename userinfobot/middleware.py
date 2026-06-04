from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware, Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import CallbackQuery, Message, TelegramObject

from .cache import SlidingWindowRateLimiter, TTLCache
from .database import MongoStore
from .keyboards import apply_button_styles, join_required


class UserGuardMiddleware(BaseMiddleware):
    def __init__(self, store: MongoStore, user_rate_limit_per_minute: int = 30, force_join_cache_seconds: int = 90) -> None:
        self.store = store
        self.rate_limiter = SlidingWindowRateLimiter(user_rate_limit_per_minute, 60)
        self.admin_cache: TTLCache[bool] = TTLCache(60, max_size=10000)
        self.force_join_cache: TTLCache[list[dict[str, Any]]] = TTLCache(force_join_cache_seconds, max_size=50000)

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = getattr(event, "from_user", None)
        if user:
            is_admin = await self._is_admin(user.id)
            data["is_owner"] = is_admin
            if not is_admin:
                decision = self.rate_limiter.check(user.id)
                if not decision.allowed:
                    await self._answer(event, f"Too many requests. Try again in {int(decision.retry_after)}s.")
                    return None
            await self.store.remember_user(user)

        if not user:
            return await handler(event, data)

        if await self.store.is_banned(user.id):
            await self._answer(event, "You are banned from using this bot.")
            return None

        settings = await self.store.settings()
        is_admin = data.get("is_owner", False)
        if settings.get("maintenance_enabled") and not is_admin:
            await self._answer(event, "Maintenance mode is enabled. Please try again later.")
            return None

        if settings.get("force_join_enabled") and not is_admin:
            channels = await self.store.force_channels()
            cache_key = self._force_cache_key(user.id, channels)
            missing = self.force_join_cache.get(cache_key)
            if missing is None:
                missing = await self._missing_channels(data["bot"], user.id, channels)
                self.force_join_cache.set(cache_key, missing)
            if missing:
                await self._answer(
                    event,
                    "Please join the required channel first.",
                    reply_markup=apply_button_styles(join_required([item["url"] for item in missing]), settings.get("button_styles")),
                )
                return None

        return await handler(event, data)

    async def _is_admin(self, user_id: int) -> bool:
        cached = self.admin_cache.get(user_id)
        if cached is not None:
            return cached
        value = await self.store.is_admin(user_id)
        self.admin_cache.set(user_id, value)
        return value

    @staticmethod
    def _force_cache_key(user_id: int, channels: list[dict[str, Any]]) -> tuple[int, tuple[str, ...]]:
        return user_id, tuple(str(channel.get("chat_id") or "") for channel in channels)

    async def _missing_channels(self, bot: Bot, user_id: int, channels: list[dict[str, Any]]) -> list[dict[str, Any]]:
        missing: list[dict[str, Any]] = []
        for channel in channels:
            chat_id = channel.get("chat_id")
            if not chat_id:
                continue
            try:
                member = await bot.get_chat_member(chat_id, user_id)
            except (TelegramBadRequest, TelegramForbiddenError):
                missing.append(channel)
                continue
            if member.status not in {"member", "administrator", "creator"}:
                missing.append(channel)
        return missing

    async def _answer(self, event: TelegramObject, text: str, reply_markup: dict | None = None) -> None:
        if isinstance(event, Message):
            await event.answer(text, reply_markup=reply_markup)
        elif isinstance(event, CallbackQuery):
            await event.answer(text, show_alert=True)
            if event.message:
                await event.message.answer(text, reply_markup=reply_markup)
