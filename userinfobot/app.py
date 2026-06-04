from __future__ import annotations

import asyncio
import os

from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application

from .config import Settings, load_settings
from .database import MongoStore
from .handlers import common_router, owner_router
from .lookup import configure_lookup_memory_cache
from .middleware import UserGuardMiddleware


def build_dispatcher(store: MongoStore, settings: Settings) -> Dispatcher:
    dp = Dispatcher(store=store, settings=settings, admin_ids=settings.admin_ids)
    guard = UserGuardMiddleware(
        store,
        user_rate_limit_per_minute=settings.user_rate_limit_per_minute,
        force_join_cache_seconds=settings.force_join_cache_seconds,
    )
    dp.message.middleware(guard)
    dp.callback_query.middleware(guard)
    dp.include_router(owner_router)
    dp.include_router(common_router)
    return dp


async def start_polling(bot: Bot, dp: Dispatcher, store: MongoStore, settings: Settings) -> None:
    await store.setup(settings.admin_ids, settings.default_watermark, settings.support_link, settings.lookup_cache_seconds)
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


async def start_webhook(bot: Bot, dp: Dispatcher, store: MongoStore, settings: Settings) -> None:
    await store.setup(settings.admin_ids, settings.default_watermark, settings.support_link, settings.lookup_cache_seconds)
    app = web.Application()

    async def healthz(_: web.Request) -> web.Response:
        return web.json_response({"ok": True})

    app.router.add_get("/healthz", healthz)
    SimpleRequestHandler(dispatcher=dp, bot=bot).register(app, path=settings.webhook_path)
    setup_application(app, dp, bot=bot)
    await bot.set_webhook(settings.webhook_url, drop_pending_updates=True)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", "8080")))
    await site.start()
    await asyncio.Event().wait()


async def main() -> None:
    settings = load_settings()
    configure_lookup_memory_cache(settings.lookup_memory_cache_seconds)
    store = MongoStore(
        settings.mongodb_uri,
        settings.database_name,
        max_pool_size=settings.mongodb_max_pool_size,
        seen_write_min_seconds=settings.seen_write_min_seconds,
    )
    bot = Bot(settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = build_dispatcher(store, settings)
    try:
        if settings.run_mode == "webhook" and settings.public_url:
            await start_webhook(bot, dp, store, settings)
        else:
            await start_polling(bot, dp, store, settings)
    finally:
        await bot.session.close()
        await store.close()
