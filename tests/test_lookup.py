from types import SimpleNamespace

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import GetChat

from userinfobot.lookup import LookupService, configure_lookup_memory_cache, profile_from_message_target


class FakeStore:
    def __init__(self, users=None, usernames=None, lookups=None):
        self.users = users or {}
        self.usernames = usernames or {}
        self.lookups = lookups or {}
        self.cached = {}
        self.remembered = []

    async def get_cached_lookup(self, key):
        return self.lookups.get(key)

    async def find_user(self, user_id):
        return self.users.get(user_id)

    async def find_user_by_username(self, username):
        return self.usernames.get(username.lower())

    async def cache_lookup(self, key, profile):
        self.cached[key] = profile

    async def remember_profile(self, profile):
        self.remembered.append(profile)


class FailingBot:
    def __init__(self):
        self.calls = 0

    async def get_chat(self, chat_id):
        self.calls += 1
        raise TelegramBadRequest(method=GetChat(chat_id=chat_id), message="chat not found")


@pytest.mark.asyncio
async def test_inaccessible_id_returns_target_id_not_requester():
    configure_lookup_memory_cache(300)
    service = LookupService(FailingBot(), FakeStore())

    profile = await service.by_user_id(8265364068)

    assert profile["id"] == 8265364068
    assert profile["source"] == "input_id"
    assert profile["confidence"] == "low"


@pytest.mark.asyncio
async def test_cached_user_is_used_before_bot_api():
    configure_lookup_memory_cache(300)
    store = FakeStore(users={12345: {"id": 12345, "first_name": "Cached", "source": "seen"}})
    service = LookupService(FailingBot(), store)

    profile = await service.by_user_id(12345)

    assert profile["first_name"] == "Cached"
    assert profile["source"] == "seen:mongo"
    assert store.cached["id:12345"]["id"] == 12345


@pytest.mark.asyncio
async def test_memory_cache_prevents_repeated_bot_api_calls():
    configure_lookup_memory_cache(300)
    bot = FailingBot()
    service = LookupService(bot, FakeStore())

    first = await service.by_user_id(99999)
    second = await service.by_user_id(99999)

    assert first["id"] == 99999
    assert second["id"] == 99999
    assert bot.calls == 1


def test_users_shared_extracts_target_user():
    shared_user = SimpleNamespace(user_id=777, first_name="Target", last_name="User", username="target_user")
    message = SimpleNamespace(users_shared=SimpleNamespace(users=[shared_user]))

    profile = profile_from_message_target(message)

    assert profile["id"] == 777
    assert profile["username"] == "target_user"
    assert profile["source"] == "users_shared"
