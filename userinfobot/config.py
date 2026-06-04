from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Iterable

from dotenv import load_dotenv


def _split_ids(raw: str) -> list[int]:
    values: list[int] = []
    for part in raw.replace(";", ",").split(","):
        item = part.strip()
        if item:
            values.append(int(item))
    return values


@dataclass(frozen=True)
class Settings:
    bot_token: str
    admin_ids: tuple[int, ...]
    mongodb_uri: str
    database_name: str = "userinfobot"
    default_watermark: str = "Default"
    support_link: str = "https://t.me/its_Xyron"
    public_url: str = ""
    run_mode: str = "polling"
    webhook_path: str = "/webhook"
    request_timeout: int = 20
    lookup_cache_seconds: int = 86400
    lookup_memory_cache_seconds: int = 300
    force_join_cache_seconds: int = 90
    seen_write_min_seconds: int = 300
    user_rate_limit_per_minute: int = 30
    broadcast_delay_seconds: float = 0.05
    mongodb_max_pool_size: int = 50

    @property
    def webhook_url(self) -> str:
        return f"{self.public_url.rstrip('/')}{self.webhook_path}"

    def is_admin(self, user_id: int | None, extra_admins: Iterable[int] = ()) -> bool:
        if user_id is None:
            return False
        return user_id in self.admin_ids or user_id in set(extra_admins)


def load_settings() -> Settings:
    load_dotenv()
    required = {
        "BOT_TOKEN": os.getenv("BOT_TOKEN", "").strip(),
        "ADMIN_IDS": os.getenv("ADMIN_IDS", "").strip(),
        "MONGODB_URI": os.getenv("MONGODB_URI", "").strip(),
    }
    missing = [name for name, value in required.items() if not value]
    if missing:
        names = ", ".join(missing)
        raise RuntimeError(f"Missing required environment variables: {names}")

    return Settings(
        bot_token=required["BOT_TOKEN"],
        admin_ids=tuple(_split_ids(required["ADMIN_IDS"])),
        mongodb_uri=required["MONGODB_URI"],
        database_name=os.getenv("MONGODB_DB", "userinfobot").strip() or "userinfobot",
        default_watermark=os.getenv("DEFAULT_WATERMARK", "Default").strip() or "Default",
        support_link=os.getenv("SUPPORT_LINK", "https://t.me/its_Xyron").strip(),
        public_url=os.getenv("PUBLIC_URL", "").strip(),
        run_mode=os.getenv("RUN_MODE", "polling").strip().lower() or "polling",
        webhook_path=os.getenv("WEBHOOK_PATH", "/webhook").strip() or "/webhook",
        request_timeout=int(os.getenv("REQUEST_TIMEOUT", "20")),
        lookup_cache_seconds=int(os.getenv("LOOKUP_CACHE_SECONDS", "86400")),
        lookup_memory_cache_seconds=int(os.getenv("LOOKUP_MEMORY_CACHE_SECONDS", "300")),
        force_join_cache_seconds=int(os.getenv("FORCE_JOIN_CACHE_SECONDS", "90")),
        seen_write_min_seconds=int(os.getenv("SEEN_WRITE_MIN_SECONDS", "300")),
        user_rate_limit_per_minute=int(os.getenv("USER_RATE_LIMIT_PER_MINUTE", "30")),
        broadcast_delay_seconds=float(os.getenv("BROADCAST_DELAY_SECONDS", "0.05")),
        mongodb_max_pool_size=int(os.getenv("MONGODB_MAX_POOL_SIZE", "50")),
    )
