from __future__ import annotations

import asyncio
import csv
from io import BytesIO, StringIO
from typing import Any

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from userinfobot.config import Settings
from userinfobot.database import MongoStore
from userinfobot.formatting import owner_dashboard
from userinfobot.lookup import lookup_memory_cache_size
from userinfobot.keyboards import (
    apply_button_styles,
    admins_menu,
    back_to_owner,
    bans_menu,
    button_picker,
    button_style_choices,
    force_channels_menu,
    owner_panel,
    users_page_menu,
)

router = Router()
OWNER_STATES: dict[int, dict[str, Any]] = {}


async def theme(store: MongoStore, markup: dict[str, Any] | None) -> dict[str, Any] | None:
    settings = await store.settings()
    return apply_button_styles(markup, settings.get("button_styles"))


async def ensure_owner(message_or_call: Message | CallbackQuery, store: MongoStore) -> bool:
    user = message_or_call.from_user
    if not user or not await store.is_admin(user.id):
        if isinstance(message_or_call, CallbackQuery):
            await message_or_call.answer("Owner only.", show_alert=True)
        else:
            await message_or_call.answer("Owner only.")
        return False
    return True


async def render_owner_home(message: Message, store: MongoStore) -> None:
    settings = await store.settings()
    stats = await store.stats()
    await message.edit_text(owner_dashboard(stats, settings), reply_markup=apply_button_styles(owner_panel(), settings.get("button_styles")), parse_mode="HTML")


async def render_force_menu(message: Message, store: MongoStore) -> None:
    settings = await store.settings()
    channels = await store.force_channels()
    await message.edit_text(
        "Force channel manager.",
        reply_markup=apply_button_styles(force_channels_menu(bool(settings.get("force_join_enabled")), channels), settings.get("button_styles")),
    )


async def render_admins(message: Message, store: MongoStore) -> None:
    ids = await store.admin_ids()
    await message.edit_text(f"Admins: {len(ids)}", reply_markup=await theme(store, admins_menu(ids)))


async def render_bans(message: Message, store: MongoStore) -> None:
    banned = await store.banned_ids()
    await message.edit_text(f"Banned users: {len(banned)}", reply_markup=await theme(store, bans_menu(banned)))


def format_user_row(user: dict[str, Any]) -> str:
    name = " ".join(part for part in [user.get("first_name"), user.get("last_name")] if part) or user.get("title") or "Unknown"
    username = f" @{user['username']}" if user.get("username") else ""
    source = user.get("source") or "saved"
    return f"{user.get('id')} - {name}{username} [{source}]"


async def render_users_page(message: Message, store: MongoStore, page: int = 0) -> None:
    per_page = 10
    users, total = await store.users_page(page, per_page)
    max_page = max(0, (max(total, 1) - 1) // per_page)
    page = max(0, min(page, max_page))
    lines = [f"Users page {page + 1}/{max_page + 1}", f"Total saved: {total}"]
    if users:
        lines.extend(format_user_row(user) for user in users)
    else:
        lines.append("No users saved yet.")
    await message.edit_text("\n".join(lines), reply_markup=await theme(store, users_page_menu(page, total, per_page)))


async def render_buttons(message: Message, store: MongoStore) -> None:
    settings = await store.settings()
    await message.edit_text("Button style picker.", reply_markup=button_picker(settings.get("button_styles")))


@router.message(Command("owner"))
@router.message(F.text.in_({"Owner Panel", "owner panel"}))
async def owner_home_message(message: Message, store: MongoStore) -> None:
    if not await ensure_owner(message, store):
        return
    settings = await store.settings()
    stats = await store.stats()
    await message.answer(owner_dashboard(stats, settings), reply_markup=apply_button_styles(owner_panel(), settings.get("button_styles")), parse_mode="HTML")


@router.callback_query(F.data == "owner:home")
async def owner_home_callback(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    await call.answer()
    if call.message:
        await render_owner_home(call.message, store)


@router.callback_query(F.data == "owner:maintenance")
async def toggle_maintenance(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    settings = await store.settings()
    enabled = not bool(settings.get("maintenance_enabled"))
    await store.set_setting("maintenance_enabled", enabled)
    await call.answer(f"Maintenance {'enabled' if enabled else 'disabled'}.", show_alert=True)
    if call.message:
        await render_owner_home(call.message, store)


@router.callback_query(F.data == "owner:watermark")
async def ask_watermark(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    OWNER_STATES[call.from_user.id] = {"action": "watermark"}
    await call.answer()
    if call.message:
        await call.message.edit_text("Send the new watermark text.", reply_markup=await theme(store, back_to_owner()))


@router.callback_query(F.data == "owner:support")
async def ask_support(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    OWNER_STATES[call.from_user.id] = {"action": "support"}
    await call.answer()
    if call.message:
        await call.message.edit_text("Send the new support link.", reply_markup=await theme(store, back_to_owner()))


@router.callback_query(F.data == "owner:force")
async def force_menu(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    await call.answer()
    if call.message:
        await render_force_menu(call.message, store)


@router.callback_query(F.data == "owner:force:toggle")
async def force_toggle(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    settings = await store.settings()
    enabled = not bool(settings.get("force_join_enabled"))
    await store.set_setting("force_join_enabled", enabled)
    await call.answer()
    if call.message:
        await render_force_menu(call.message, store)


@router.callback_query(F.data == "owner:force:add")
async def force_add_prompt(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    OWNER_STATES[call.from_user.id] = {"action": "force_add"}
    await call.answer()
    if call.message:
        await call.message.edit_text("Send channel username or link. Example: @channel or https://t.me/channel", reply_markup=await theme(store, back_to_owner()))


@router.callback_query(F.data.startswith("owner:force:remove:"))
async def force_remove(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    object_id = call.data.rsplit(":", 1)[-1]
    await store.remove_force_channel(object_id)
    await call.answer()
    if call.message:
        await render_force_menu(call.message, store)


@router.callback_query(F.data == "owner:admins")
async def admins(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    await call.answer()
    if call.message:
        await render_admins(call.message, store)


@router.callback_query(F.data == "owner:admin:add")
async def admin_add_prompt(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    OWNER_STATES[call.from_user.id] = {"action": "admin_add"}
    await call.answer()
    if call.message:
        await call.message.edit_text("Send admin user ID.", reply_markup=await theme(store, back_to_owner()))


@router.callback_query(F.data.startswith("owner:admin:remove:"))
async def admin_remove(call: CallbackQuery, store: MongoStore, admin_ids: tuple[int, ...]) -> None:
    if not await ensure_owner(call, store):
        return
    user_id = int(call.data.rsplit(":", 1)[-1])
    await store.remove_admin(user_id, admin_ids)
    await call.answer()
    if call.message:
        await render_admins(call.message, store)


@router.callback_query(F.data == "owner:bans")
async def bans(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    await call.answer()
    if call.message:
        await render_bans(call.message, store)


@router.callback_query(F.data == "owner:ban:add")
async def ban_prompt(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    OWNER_STATES[call.from_user.id] = {"action": "ban_add"}
    await call.answer()
    if call.message:
        await call.message.edit_text("Send user ID to ban.", reply_markup=await theme(store, back_to_owner()))


@router.callback_query(F.data.startswith("owner:ban:remove:"))
async def ban_remove(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    user_id = int(call.data.rsplit(":", 1)[-1])
    await store.unban(user_id)
    await call.answer()
    if call.message:
        await render_bans(call.message, store)


@router.callback_query(F.data == "owner:users")
async def users(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    await call.answer()
    if call.message:
        await render_users_page(call.message, store, 0)


@router.callback_query(F.data.startswith("owner:users:page:"))
async def users_page(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    page = int(call.data.rsplit(":", 1)[-1])
    await call.answer()
    if call.message:
        await render_users_page(call.message, store, page)


@router.callback_query(F.data == "owner:cache")
async def cache_stats(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    await call.answer()
    stats = await store.stats()
    if call.message:
        await call.message.edit_text(
            f"Cached lookups: {stats['cache']}\nMemory cache: {lookup_memory_cache_size()}",
            reply_markup=await theme(store, back_to_owner()),
        )


@router.callback_query(F.data == "owner:broadcast")
async def broadcast_prompt(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    OWNER_STATES[call.from_user.id] = {"action": "broadcast"}
    await call.answer()
    if call.message:
        await call.message.edit_text("Send broadcast text. It will be sent to all saved users.", reply_markup=await theme(store, back_to_owner()))


@router.callback_query(F.data == "owner:datefix")
async def datefix_prompt(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    OWNER_STATES[call.from_user.id] = {"action": "datefix"}
    await call.answer()
    if call.message:
        await call.message.edit_text("Send: user_id year month\nExample: 8265364068 2026 5", reply_markup=await theme(store, back_to_owner()))


@router.callback_query(F.data == "owner:export")
async def export_users(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    await call.answer()
    users = await store.recent_users(100000)
    buffer = StringIO()
    writer = csv.DictWriter(buffer, fieldnames=["id", "first_name", "last_name", "username", "language_code", "source"])
    writer.writeheader()
    for user in users:
        writer.writerow({field: user.get(field, "") for field in writer.fieldnames})
    payload = BytesIO(buffer.getvalue().encode("utf-8"))
    if call.message:
        await call.message.answer_document(BufferedInputFile(payload.getvalue(), filename="users.csv"))


@router.callback_query(F.data == "owner:buttons")
async def buttons(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    await call.answer()
    if call.message:
        await render_buttons(call.message, store)


@router.callback_query(F.data.startswith("owner:button:role:"))
async def button_role(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    role = call.data.rsplit(":", 1)[-1]
    await call.answer()
    if call.message:
        await call.message.edit_text(f"Choose style for {role}.", reply_markup=button_style_choices(role))


@router.callback_query(F.data.startswith("owner:button:set:"))
async def button_set(call: CallbackQuery, store: MongoStore) -> None:
    if not await ensure_owner(call, store):
        return
    _, _, _, role, style = call.data.split(":", 4)
    await store.patch_button_style(role, style)
    await call.answer()
    if call.message:
        await render_buttons(call.message, store)


@router.message(Command("users"))
async def users_command(message: Message, store: MongoStore) -> None:
    if not await ensure_owner(message, store):
        return
    users, total = await store.users_page(0, 20)
    lines = [f"Total saved: {total}"]
    lines.extend(format_user_row(user) for user in users)
    await message.answer("\n".join(lines) if users else "No users yet.")


@router.message(Command("ban"))
async def ban_command(message: Message, store: MongoStore) -> None:
    if not await ensure_owner(message, store):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip().isdigit():
        await message.answer("Usage: /ban <user_id>")
        return
    await store.ban(int(parts[1]))
    await message.answer("User banned.")


@router.message(Command("unban"))
async def unban_command(message: Message, store: MongoStore) -> None:
    if not await ensure_owner(message, store):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip().isdigit():
        await message.answer("Usage: /unban <user_id>")
        return
    await store.unban(int(parts[1]))
    await message.answer("User unbanned.")


@router.message(Command("maintenance"))
async def maintenance_command(message: Message, store: MongoStore) -> None:
    if not await ensure_owner(message, store):
        return
    settings = await store.settings()
    enabled = not bool(settings.get("maintenance_enabled"))
    await store.set_setting("maintenance_enabled", enabled)
    await message.answer(f"Maintenance {'enabled' if enabled else 'disabled'}.")


@router.message(Command("broadcast"))
async def broadcast_command(message: Message, store: MongoStore) -> None:
    if not await ensure_owner(message, store):
        return
    OWNER_STATES[message.from_user.id] = {"action": "broadcast"}
    await message.answer("Send broadcast text.")


@router.message(Command("datefix"))
async def datefix_command(message: Message, store: MongoStore) -> None:
    if not await ensure_owner(message, store):
        return
    parts = (message.text or "").split()
    if len(parts) != 4 or not all(part.isdigit() for part in parts[1:]):
        await message.answer("Usage: /datefix <user_id> <year> <month>")
        return
    user_id, year, month = map(int, parts[1:])
    if not 1 <= month <= 12:
        await message.answer("Month must be 1-12.")
        return
    await store.set_date_correction(user_id, year, month)
    await message.answer("Registration date correction saved.")


@router.message(Command("cancel"), lambda message: bool(message.from_user and message.from_user.id in OWNER_STATES))
async def cancel_owner_state(message: Message, store: MongoStore) -> None:
    if not await ensure_owner(message, store):
        return
    if message.from_user:
        OWNER_STATES.pop(message.from_user.id, None)
    await message.answer("Cancelled.", reply_markup=await theme(store, owner_panel()))


@router.message(Command("export"))
async def export_command(message: Message, store: MongoStore) -> None:
    if not await ensure_owner(message, store):
        return
    users = await store.recent_users(100000)
    buffer = StringIO()
    writer = csv.DictWriter(buffer, fieldnames=["id", "first_name", "last_name", "username", "language_code", "source"])
    writer.writeheader()
    for user in users:
        writer.writerow({field: user.get(field, "") for field in writer.fieldnames})
    await message.answer_document(BufferedInputFile(buffer.getvalue().encode("utf-8"), filename="users.csv"))


@router.message(lambda message: bool(message.from_user and message.from_user.id in OWNER_STATES))
async def owner_state_handler(message: Message, store: MongoStore, bot: Bot, settings: Settings) -> None:
    if not message.from_user or not await store.is_admin(message.from_user.id):
        return
    state = OWNER_STATES.pop(message.from_user.id, None)
    if not state:
        return

    text = (message.text or "").strip()
    action = state["action"]
    if action == "watermark":
        await store.set_setting("watermark", text or "Default")
        await message.answer("Watermark saved.", reply_markup=await theme(store, owner_panel()))
    elif action == "support":
        await store.set_setting("support_link", text)
        await message.answer("Support link saved.", reply_markup=await theme(store, owner_panel()))
    elif action == "force_add":
        chat_id = text
        url = text
        if text.startswith("https://t.me/"):
            username = text.rstrip("/").rsplit("/", 1)[-1]
            chat_id = f"@{username}"
        elif text.startswith("t.me/"):
            username = text.rstrip("/").rsplit("/", 1)[-1]
            chat_id = f"@{username}"
            url = f"https://{text}"
        elif text.startswith("@"):
            url = f"https://t.me/{text.lstrip('@')}"
        await store.add_force_channel(chat_id, url)
        await message.answer("Force channel saved.", reply_markup=await theme(store, owner_panel()))
    elif action == "admin_add" and text.isdigit():
        await store.add_admin(int(text))
        await message.answer("Admin added.", reply_markup=await theme(store, owner_panel()))
    elif action == "ban_add" and text.isdigit():
        await store.ban(int(text))
        await message.answer("User banned.", reply_markup=await theme(store, owner_panel()))
    elif action == "broadcast":
        user_ids = await store.all_user_ids()
        sent = 0
        failed = 0
        delay = settings.broadcast_delay_seconds
        for user_id in user_ids:
            try:
                await bot.send_message(user_id, text)
                sent += 1
            except Exception:
                failed += 1
            if delay > 0:
                await asyncio.sleep(delay)
        await message.answer(f"Broadcast done. Sent: {sent}. Failed: {failed}.", reply_markup=await theme(store, owner_panel()))
    elif action == "datefix":
        parts = text.split()
        if len(parts) != 3 or not all(part.isdigit() for part in parts):
            await message.answer("Invalid input. Send: user_id year month", reply_markup=await theme(store, owner_panel()))
            return
        user_id, year, month = map(int, parts)
        if not 1 <= month <= 12:
            await message.answer("Month must be 1-12.", reply_markup=await theme(store, owner_panel()))
            return
        await store.set_date_correction(user_id, year, month)
        await message.answer("Registration date correction saved.", reply_markup=await theme(store, owner_panel()))
    else:
        await message.answer("Invalid input.", reply_markup=await theme(store, owner_panel()))
