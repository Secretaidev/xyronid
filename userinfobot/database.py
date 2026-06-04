from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo.errors import OperationFailure

from .cache import TTLCache
from .keyboards import DEFAULT_STYLES


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MongoStore:
    def __init__(self, uri: str, database_name: str, max_pool_size: int = 50, seen_write_min_seconds: int = 300) -> None:
        self.client = AsyncIOMotorClient(
            uri,
            tz_aware=True,
            maxPoolSize=max(1, int(max_pool_size)),
            serverSelectionTimeoutMS=8000,
            appname="telegram-userinfo-bot",
        )
        self.db: AsyncIOMotorDatabase = self.client[database_name]
        self._seen_write_cache: TTLCache[bool] = TTLCache(seen_write_min_seconds, max_size=50000)

    async def setup(self, admin_ids: tuple[int, ...], watermark: str, support_link: str, lookup_cache_seconds: int = 86400) -> None:
        await self.db.users.create_index("id", unique=True)
        await self.db.users.create_index("username")
        await self.db.users.create_index("updated_at")
        await self.db.lookup_cache.create_index("key", unique=True)
        await self._ensure_lookup_ttl_index(lookup_cache_seconds)
        await self.db.admins.create_index("user_id", unique=True)
        await self.db.bans.create_index("user_id", unique=True)
        await self.db.force_channels.create_index("chat_id")
        await self.db.date_corrections.create_index("user_id", unique=True)
        for admin_id in admin_ids:
            await self.add_admin(admin_id, owner=True)
        await self.db.settings.update_one(
            {"_id": "global"},
            {
                "$setOnInsert": {
                    "watermark": watermark,
                    "support_link": support_link,
                    "maintenance_enabled": False,
                    "force_join_enabled": False,
                    "button_styles": DEFAULT_STYLES,
                    "created_at": utcnow(),
                }
            },
            upsert=True,
        )

    async def close(self) -> None:
        self.client.close()

    async def _ensure_lookup_ttl_index(self, lookup_cache_seconds: int) -> None:
        seconds = max(60, int(lookup_cache_seconds))
        try:
            await self.db.lookup_cache.create_index("updated_at", expireAfterSeconds=seconds, name="lookup_cache_ttl")
        except OperationFailure:
            await self.db.lookup_cache.drop_index("lookup_cache_ttl")
            await self.db.lookup_cache.create_index("updated_at", expireAfterSeconds=seconds, name="lookup_cache_ttl")

    async def settings(self) -> dict[str, Any]:
        data = await self.db.settings.find_one({"_id": "global"}) or {}
        data.setdefault("watermark", "Default")
        data.setdefault("support_link", "https://t.me/its_Xyron")
        data.setdefault("maintenance_enabled", False)
        data.setdefault("force_join_enabled", False)
        data.setdefault("button_styles", DEFAULT_STYLES)
        return data

    async def set_setting(self, key: str, value: Any) -> None:
        await self.db.settings.update_one({"_id": "global"}, {"$set": {key: value, "updated_at": utcnow()}}, upsert=True)

    async def patch_button_style(self, role: str, style: str) -> None:
        await self.db.settings.update_one(
            {"_id": "global"},
            {"$set": {f"button_styles.{role}": style, "updated_at": utcnow()}},
            upsert=True,
        )

    async def remember_user(self, user: Any, source: str = "seen") -> None:
        if not user:
            return
        user_id = getattr(user, "id", None)
        if not user_id:
            return
        cache_key = f"seen:{user_id}:{source}"
        if self._seen_write_cache.get(cache_key):
            return
        doc = self.user_to_doc(user, source=source)
        await self.db.users.update_one(
            {"id": user_id},
            {
                "$set": {**doc, "updated_at": utcnow()},
                "$setOnInsert": {"created_at": utcnow()},
                "$inc": {"seen_count": 1},
            },
            upsert=True,
        )
        self._seen_write_cache.set(cache_key, True)

    async def remember_profile(self, profile: dict[str, Any]) -> None:
        user_id = profile.get("id")
        if not user_id:
            return
        await self.db.users.update_one(
            {"id": int(user_id)},
            {
                "$set": {**profile, "updated_at": utcnow()},
                "$setOnInsert": {"created_at": utcnow()},
            },
            upsert=True,
        )

    @staticmethod
    def user_to_doc(user: Any, source: str = "seen") -> dict[str, Any]:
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
        }

    async def find_user(self, user_id: int) -> dict[str, Any] | None:
        return await self.db.users.find_one({"id": int(user_id)}, {"_id": False})

    async def find_user_by_username(self, username: str) -> dict[str, Any] | None:
        return await self.db.users.find_one({"username": {"$regex": f"^{username}$", "$options": "i"}}, {"_id": False})

    async def add_admin(self, user_id: int, owner: bool = False) -> None:
        await self.db.admins.update_one(
            {"user_id": int(user_id)},
            {"$set": {"user_id": int(user_id), "owner": owner, "updated_at": utcnow()}, "$setOnInsert": {"created_at": utcnow()}},
            upsert=True,
        )

    async def remove_admin(self, user_id: int, protected_ids: tuple[int, ...]) -> bool:
        if int(user_id) in protected_ids:
            return False
        result = await self.db.admins.delete_one({"user_id": int(user_id), "owner": {"$ne": True}})
        return result.deleted_count > 0

    async def admin_ids(self) -> list[int]:
        cursor = self.db.admins.find({}, {"user_id": True, "_id": False})
        return [int(doc["user_id"]) async for doc in cursor]

    async def is_admin(self, user_id: int | None) -> bool:
        if user_id is None:
            return False
        return await self.db.admins.find_one({"user_id": int(user_id)}) is not None

    async def ban(self, user_id: int, reason: str | None = None) -> None:
        await self.db.bans.update_one(
            {"user_id": int(user_id)},
            {"$set": {"user_id": int(user_id), "reason": reason or "", "updated_at": utcnow()}, "$setOnInsert": {"created_at": utcnow()}},
            upsert=True,
        )

    async def unban(self, user_id: int) -> bool:
        result = await self.db.bans.delete_one({"user_id": int(user_id)})
        return result.deleted_count > 0

    async def is_banned(self, user_id: int | None) -> bool:
        if user_id is None:
            return False
        return await self.db.bans.find_one({"user_id": int(user_id)}) is not None

    async def banned_ids(self) -> list[int]:
        cursor = self.db.bans.find({}, {"user_id": True, "_id": False}).sort("created_at", -1)
        return [int(doc["user_id"]) async for doc in cursor]

    async def add_force_channel(self, chat_id: str, url: str, title: str | None = None) -> None:
        await self.db.force_channels.update_one(
            {"chat_id": chat_id},
            {"$set": {"chat_id": chat_id, "url": url, "title": title or chat_id, "updated_at": utcnow()}, "$setOnInsert": {"created_at": utcnow()}},
            upsert=True,
        )

    async def remove_force_channel(self, object_id: str) -> bool:
        from bson import ObjectId

        result = await self.db.force_channels.delete_one({"_id": ObjectId(object_id)})
        return result.deleted_count > 0

    async def force_channels(self) -> list[dict[str, Any]]:
        cursor = self.db.force_channels.find({}).sort("created_at", 1)
        docs: list[dict[str, Any]] = []
        async for doc in cursor:
            doc["_id"] = str(doc["_id"])
            docs.append(doc)
        return docs

    async def cache_lookup(self, key: str, profile: dict[str, Any]) -> None:
        await self.db.lookup_cache.update_one(
            {"key": key},
            {"$set": {"key": key, "profile": profile, "updated_at": utcnow()}, "$setOnInsert": {"created_at": utcnow()}},
            upsert=True,
        )

    async def get_cached_lookup(self, key: str) -> dict[str, Any] | None:
        doc = await self.db.lookup_cache.find_one({"key": key}, {"_id": False})
        return doc.get("profile") if doc else None

    async def date_correction(self, user_id: int) -> dict[str, Any] | None:
        return await self.db.date_corrections.find_one({"user_id": int(user_id)}, {"_id": False})

    async def set_date_correction(self, user_id: int, year: int, month: int) -> None:
        await self.db.date_corrections.update_one(
            {"user_id": int(user_id)},
            {"$set": {"user_id": int(user_id), "year": year, "month": month, "updated_at": utcnow()}},
            upsert=True,
        )

    async def stats(self) -> dict[str, int]:
        users, admins, banned, cache = await self.count_many()
        return {"users": users, "admins": admins, "banned": banned, "cache": cache}

    async def count_many(self) -> tuple[int, int, int, int]:
        return await self.db.users.count_documents({}), await self.db.admins.count_documents({}), await self.db.bans.count_documents({}), await self.db.lookup_cache.count_documents({})

    async def recent_users(self, limit: int = 20) -> list[dict[str, Any]]:
        cursor = self.db.users.find({}, {"_id": False}).sort("updated_at", -1).limit(limit)
        return [doc async for doc in cursor]

    async def users_page(self, page: int = 0, per_page: int = 10) -> tuple[list[dict[str, Any]], int]:
        page = max(0, int(page))
        per_page = max(1, min(int(per_page), 50))
        total = await self.db.users.count_documents({})
        cursor = self.db.users.find({}, {"_id": False}).sort("updated_at", -1).skip(page * per_page).limit(per_page)
        return [doc async for doc in cursor], total

    async def all_user_ids(self) -> list[int]:
        cursor = self.db.users.find({"id": {"$gt": 0}, "type": {"$ne": "chat"}}, {"id": True, "_id": False})
        return [int(doc["id"]) async for doc in cursor if doc.get("id")]
