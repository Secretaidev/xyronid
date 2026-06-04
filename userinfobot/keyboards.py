from __future__ import annotations

from collections.abc import Iterable
from copy import deepcopy
from typing import Any

Button = dict[str, Any]
InlineMarkup = dict[str, list[list[Button]]]
ReplyMarkup = dict[str, Any]

VALID_STYLES = {"primary", "success", "danger"}
DEFAULT_STYLES = {
    "primary": "primary",
    "success": "success",
    "danger": "danger",
    "copy": "primary",
    "back": "danger",
}


def style_or_default(style: str | None, fallback: str = "primary") -> str:
    if style in VALID_STYLES:
        return style
    return fallback


def merged_styles(styles: dict[str, str] | None = None) -> dict[str, str]:
    merged = {**DEFAULT_STYLES}
    for role, value in (styles or {}).items():
        if role in merged and value in VALID_STYLES:
            merged[role] = value
    return merged


def button_role(button: Button) -> str:
    text = str(button.get("text", "")).lower()
    callback = str(button.get("callback_data", "")).lower()
    if "copy_text" in button:
        return "copy"
    if "unban" in text or "unban" in callback:
        return "success"
    if any(word in text for word in ["back", "close", "cancel", "remove", "unban", "ban"]):
        return "back" if any(word in text for word in ["back", "close", "cancel"]) else "danger"
    if any(word in callback for word in ["back", "close", "remove", "ban"]):
        return "back" if any(word in callback for word in ["back", "close"]) else "danger"
    return str(button.get("style") or "primary")


def apply_button_styles(markup: dict[str, Any] | None, styles: dict[str, str] | None = None) -> dict[str, Any] | None:
    if not markup:
        return markup
    themed = deepcopy(markup)
    style_map = merged_styles(styles)
    rows = themed.get("inline_keyboard") or themed.get("keyboard") or []
    for row in rows:
        for button in row:
            if isinstance(button, dict) and "style" in button:
                role = button_role(button)
                button["style"] = style_map.get(role, style_or_default(button.get("style")))
    return themed


def inline_button(
    text: str,
    *,
    callback_data: str | None = None,
    url: str | None = None,
    copy_text: str | int | None = None,
    style: str | None = "primary",
) -> Button:
    button: Button = {"text": str(text)}
    if style:
        button["style"] = style_or_default(style)
    if copy_text is not None:
        button["copy_text"] = {"text": str(copy_text)}
    elif url:
        button["url"] = url
    else:
        button["callback_data"] = callback_data or "noop"
    return button


def inline_keyboard(rows: Iterable[Iterable[Button]]) -> InlineMarkup:
    return {"inline_keyboard": [list(row) for row in rows]}


def reply_button(text: str, *, style: str | None = "primary") -> Button:
    button: Button = {"text": text}
    if style:
        button["style"] = style_or_default(style)
    return button


def request_user_button(text: str = "Pick User", *, request_id: int = 1001, style: str = "success") -> Button:
    return {
        "text": text,
        "style": style_or_default(style),
        "request_users": {
            "request_id": request_id,
            "max_quantity": 1,
            "request_name": True,
            "request_username": True,
            "request_photo": True,
        },
    }


def request_chat_button(text: str = "Pick Chat", *, request_id: int = 1002, style: str = "primary") -> Button:
    return {
        "text": text,
        "style": style_or_default(style),
        "request_chat": {
            "request_id": request_id,
            "chat_is_channel": False,
            "bot_is_member": False,
            "request_title": True,
            "request_username": True,
            "request_photo": True,
        },
    }


def reply_keyboard(rows: Iterable[Iterable[Button]]) -> ReplyMarkup:
    return {
        "keyboard": [list(row) for row in rows],
        "resize_keyboard": True,
        "is_persistent": True,
    }


def main_menu(is_owner: bool = False) -> ReplyMarkup:
    rows = [
        [reply_button("My Info", style="primary"), reply_button("Lookup User", style="success")],
        [request_user_button("Pick User", style="success"), request_chat_button("Pick Chat", style="primary")],
        [reply_button("Help", style="primary"), reply_button("Support", style="success")],
    ]
    if is_owner:
        rows.append([reply_button("Owner Panel", style="danger")])
    return reply_keyboard(rows)


def join_required(channels: list[str]) -> InlineMarkup:
    rows: list[list[Button]] = []
    for channel in channels:
        rows.append([inline_button("Join channel", url=channel, style="primary")])
    rows.append([inline_button("I joined", callback_data="force:check", style="success")])
    return inline_keyboard(rows)


def user_info_actions(user_id: int | None, username: str | None = None) -> InlineMarkup:
    rows: list[list[Button]] = []
    if user_id is not None:
        row = [inline_button("Copy ID", copy_text=user_id, style="primary")]
        if user_id > 0:
            row.append(inline_button("Open profile", url=f"tg://user?id={user_id}", style="success"))
        rows.append(row)
    if username:
        rows.append([inline_button("Copy username", copy_text=f"@{username}", style="primary")])
    rows.append([inline_button("Close", callback_data="close", style="danger")])
    return inline_keyboard(rows)


def owner_panel() -> InlineMarkup:
    return inline_keyboard(
        [
            [
                inline_button("Maintenance", callback_data="owner:maintenance", style="danger"),
                inline_button("Watermark", callback_data="owner:watermark", style="primary"),
            ],
            [
                inline_button("Support link", callback_data="owner:support", style="primary"),
                inline_button("Force channels", callback_data="owner:force", style="success"),
            ],
            [
                inline_button("Admins", callback_data="owner:admins", style="primary"),
                inline_button("Ban users", callback_data="owner:bans", style="danger"),
            ],
            [
                inline_button("Users", callback_data="owner:users", style="success"),
                inline_button("Broadcast", callback_data="owner:broadcast", style="primary"),
            ],
            [
                inline_button("Button picker", callback_data="owner:buttons", style="success"),
                inline_button("Cache stats", callback_data="owner:cache", style="primary"),
            ],
            [inline_button("Date corrections", callback_data="owner:datefix", style="success")],
            [inline_button("Export users", callback_data="owner:export", style="primary")],
        ]
    )


def back_to_owner() -> InlineMarkup:
    return inline_keyboard([[inline_button("Back", callback_data="owner:home", style="danger")]])


def force_channels_menu(enabled: bool, channels: list[dict[str, Any]]) -> InlineMarkup:
    state = "ON" if enabled else "OFF"
    state_style = "success" if enabled else "danger"
    rows: list[list[Button]] = [[inline_button(f"Force join: {state}", callback_data="owner:force:toggle", style=state_style)]]
    for channel in channels:
        label = channel.get("title") or channel.get("chat_id") or channel.get("url")
        rows.append([inline_button(f"Remove {label}", callback_data=f"owner:force:remove:{channel['_id']}", style="danger")])
    rows.append([inline_button("Add channel", callback_data="owner:force:add", style="success")])
    rows.append([inline_button("Back", callback_data="owner:home", style="danger")])
    return inline_keyboard(rows)


def admins_menu(admin_ids: list[int]) -> InlineMarkup:
    rows = [[inline_button("Add admin", callback_data="owner:admin:add", style="success")]]
    for admin_id in admin_ids:
        rows.append([inline_button(f"Remove {admin_id}", callback_data=f"owner:admin:remove:{admin_id}", style="danger")])
    rows.append([inline_button("Back", callback_data="owner:home", style="danger")])
    return inline_keyboard(rows)


def bans_menu(banned_ids: list[int]) -> InlineMarkup:
    rows = [[inline_button("Ban user", callback_data="owner:ban:add", style="danger")]]
    for user_id in banned_ids[:30]:
        rows.append([inline_button(f"Unban {user_id}", callback_data=f"owner:ban:remove:{user_id}", style="success")])
    rows.append([inline_button("Back", callback_data="owner:home", style="danger")])
    return inline_keyboard(rows)


def users_page_menu(page: int, total: int, per_page: int = 10) -> InlineMarkup:
    max_page = max(0, (max(total, 1) - 1) // per_page)
    previous_page = max(0, page - 1)
    next_page = min(max_page, page + 1)
    rows: list[list[Button]] = []
    nav: list[Button] = []
    if page > 0:
        nav.append(inline_button("Previous", callback_data=f"owner:users:page:{previous_page}", style="primary"))
    if page < max_page:
        nav.append(inline_button("Next", callback_data=f"owner:users:page:{next_page}", style="primary"))
    if nav:
        rows.append(nav)
    rows.append([inline_button("Export all", callback_data="owner:export", style="success")])
    rows.append([inline_button("Back", callback_data="owner:home", style="danger")])
    return inline_keyboard(rows)


def button_picker(current: dict[str, str] | None = None) -> InlineMarkup:
    current = {**DEFAULT_STYLES, **(current or {})}
    rows: list[list[Button]] = []
    for role in ["primary", "success", "danger", "copy", "back"]:
        rows.append([inline_button(f"{role}: {current[role]}", callback_data=f"owner:button:role:{role}", style=current[role])])
    rows.append([inline_button("Back", callback_data="owner:home", style="danger")])
    return inline_keyboard(rows)


def button_style_choices(role: str) -> InlineMarkup:
    return inline_keyboard(
        [
            [inline_button("Blue primary", callback_data=f"owner:button:set:{role}:primary", style="primary")],
            [inline_button("Green success", callback_data=f"owner:button:set:{role}:success", style="success")],
            [inline_button("Red danger", callback_data=f"owner:button:set:{role}:danger", style="danger")],
            [inline_button("Back", callback_data="owner:buttons", style="danger")],
        ]
    )
