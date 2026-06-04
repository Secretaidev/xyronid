from __future__ import annotations

from hashlib import md5

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, InlineQuery, InlineQueryResultArticle, InputTextMessageContent, Message

from userinfobot.database import MongoStore
from userinfobot.formatting import format_user_info
from userinfobot.keyboards import apply_button_styles, join_required, main_menu, user_info_actions
from userinfobot.lookup import LookupService
from userinfobot.parser import TargetKind, TargetQuery
from userinfobot.parser import parse_text_target
from userinfobot.registration import estimate_registration_date

router = Router()


async def send_profile(message: Message, profile: dict, store: MongoStore) -> None:
    settings = await store.settings()
    correction = await store.date_correction(profile["id"]) if profile.get("id") else None
    estimate = estimate_registration_date(profile.get("id"), correction)
    await message.answer(
        format_user_info(profile, estimate, settings.get("watermark", "Default")),
        reply_markup=apply_button_styles(user_info_actions(profile.get("id"), profile.get("username")), settings.get("button_styles")),
        parse_mode="HTML",
    )


def inline_notice(title: str, text: str, reply_markup: dict | None = None) -> InlineQueryResultArticle:
    return InlineQueryResultArticle(
        id=md5(f"{title}:{text}".encode("utf-8")).hexdigest(),
        title=title,
        description=text[:120],
        input_message_content=InputTextMessageContent(message_text=text),
        reply_markup=reply_markup,
    )


async def missing_force_channels(bot: Bot, user_id: int, store: MongoStore) -> list[dict]:
    missing: list[dict] = []
    for channel in await store.force_channels():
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


@router.message(Command("start"))
async def start(message: Message, store: MongoStore) -> None:
    is_owner = await store.is_admin(message.from_user.id if message.from_user else None)
    settings = await store.settings()
    text = (
        "Welcome.\n"
        "Send any Telegram user ID, @username, t.me link, forwarded message, or reply to a message.\n"
        f"Support: {settings.get('support_link')}"
    )
    await message.answer(text, reply_markup=apply_button_styles(main_menu(is_owner=is_owner), settings.get("button_styles")))


@router.message(Command("help"))
async def help_command(message: Message) -> None:
    await message.answer(
        "Use /me for your info, /id for your ID, or /info <id or username> for any target the bot can access.\n"
        "You can also forward a message, reply to a message, or paste a t.me link."
    )


@router.message(Command("cancel"))
async def cancel_command(message: Message) -> None:
    await message.answer("No active action. Send /help to see what I can do.")


@router.message(Command("settings"))
async def settings_command(message: Message, store: MongoStore) -> None:
    settings = await store.settings()
    await message.answer(
        "Current settings:\n"
        f"Watermark: {settings.get('watermark')}\n"
        f"Support: {settings.get('support_link')}\n"
        f"Maintenance: {'ON' if settings.get('maintenance_enabled') else 'OFF'}\n"
        f"Force join: {'ON' if settings.get('force_join_enabled') else 'OFF'}"
    )


@router.message(Command("id"))
async def id_command(message: Message) -> None:
    if not message.from_user:
        await message.answer("No user attached to this message.")
        return
    await message.answer(f"Your ID: <code>{message.from_user.id}</code>", parse_mode="HTML")


@router.message(Command("me"))
async def me_command(message: Message, store: MongoStore) -> None:
    if not message.from_user:
        await message.answer("No user attached to this message.")
        return
    profile = MongoStore.user_to_doc(message.from_user, source="self")
    await store.remember_profile(profile)
    await send_profile(message, profile, store)


@router.message(Command("info"))
async def info_command(message: Message, command: CommandObject, bot: Bot, store: MongoStore) -> None:
    lookup = LookupService(bot, store)
    text = command.args or ""
    profile, query = await lookup.resolve_message(message, text)
    if not profile:
        if query.kind is TargetKind.UNKNOWN:
            await message.answer("Send a valid user ID, @username, t.me link, forward, or reply. I will not replace an unknown target with your own profile.")
            return
    await send_profile(message, profile, store)


@router.message(F.text.in_({"My Info", "my info"}))
async def menu_me(message: Message, store: MongoStore) -> None:
    await me_command(message, store)


@router.message(F.text.in_({"Help", "help"}))
async def menu_help(message: Message) -> None:
    await help_command(message)


@router.message(F.text.in_({"Support", "support"}))
async def support(message: Message, store: MongoStore) -> None:
    settings = await store.settings()
    await message.answer(f"Support: {settings.get('support_link')}")


@router.message(F.text.in_({"Lookup User", "lookup user"}))
async def lookup_prompt(message: Message) -> None:
    await message.answer("Send an ID, @username, t.me link, forwarded message, or reply to a message.")


@router.callback_query(F.data == "close")
async def close_message(call: CallbackQuery) -> None:
    await call.answer()
    if call.message:
        await call.message.delete()


@router.callback_query(F.data == "force:check")
async def force_check(call: CallbackQuery) -> None:
    await call.answer("Checked. Send /start again if the channel requirement is complete.", show_alert=True)


@router.inline_query()
async def inline_lookup(query: InlineQuery, bot: Bot, store: MongoStore) -> None:
    await store.remember_user(query.from_user, source="inline")
    settings = await store.settings()
    is_admin = await store.is_admin(query.from_user.id)
    if await store.is_banned(query.from_user.id):
        await query.answer([inline_notice("Access denied", "You are banned from using this bot.")], cache_time=5, is_personal=True)
        return
    if settings.get("maintenance_enabled") and not is_admin:
        await query.answer([inline_notice("Maintenance", "Maintenance mode is enabled. Please try again later.")], cache_time=5, is_personal=True)
        return
    if settings.get("force_join_enabled") and not is_admin:
        missing = await missing_force_channels(bot, query.from_user.id, store)
        if missing:
            markup = apply_button_styles(join_required([item["url"] for item in missing]), settings.get("button_styles"))
            await query.answer([inline_notice("Join required", "Please join the required channel first.", markup)], cache_time=5, is_personal=True)
            return

    target = parse_text_target(query.query)
    if target.kind is TargetKind.UNKNOWN:
        result = InlineQueryResultArticle(
            id="help",
            title="Send a Telegram ID, username, or t.me link",
            description="Example: @username or 8265364068",
            input_message_content=InputTextMessageContent(
                message_text="Send a Telegram ID, @username, or t.me link to get best-available info."
            ),
        )
        await query.answer([result], cache_time=5, is_personal=True)
        return

    lookup = LookupService(bot, store)
    profile = await lookup.resolve_query(target)
    correction = await store.date_correction(profile["id"]) if profile.get("id") else None
    estimate = estimate_registration_date(profile.get("id"), correction)
    text = format_user_info(profile, estimate, settings.get("watermark", "Default"))
    result_id = md5(f"{target.kind}:{target.value}".encode("utf-8")).hexdigest()
    result = InlineQueryResultArticle(
        id=result_id,
        title=str(profile.get("username") or profile.get("id") or target.value),
        description=str(profile.get("source") or "best available info"),
        input_message_content=InputTextMessageContent(message_text=text, parse_mode="HTML"),
        reply_markup=apply_button_styles(user_info_actions(profile.get("id"), profile.get("username")), settings.get("button_styles")),
    )
    await query.answer([result], cache_time=15, is_personal=True)


@router.message()
async def smart_text_lookup(message: Message, bot: Bot, store: MongoStore) -> None:
    lookup = LookupService(bot, store)
    profile, query = await lookup.resolve_message(message)
    if not profile:
        if query == TargetQuery(TargetKind.UNKNOWN, None, ""):
            await message.answer("Reply, forward, or send an ID/@username/t.me link.")
        else:
            await message.answer("I could not detect a target. Send a user ID, @username, t.me link, forward, or reply.")
        return
    await send_profile(message, profile, store)
