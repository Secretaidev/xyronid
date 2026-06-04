from __future__ import annotations

from html import escape
from typing import Any

from .registration import DateEstimate


def yn(value: Any) -> str:
    if value is True:
        return "Yes"
    if value is False:
        return "No"
    return "Unknown"


def user_display_name(profile: dict[str, Any]) -> str:
    name = " ".join(part for part in [profile.get("first_name"), profile.get("last_name")] if part)
    return name or profile.get("title") or "Unknown"


def format_user_info(profile: dict[str, Any], estimate: DateEstimate, watermark: str) -> str:
    user_id = profile.get("id")
    username = profile.get("username")
    lines = [
        f"<b>{escape(user_display_name(profile))}</b>",
        f"ID: <code>{escape(str(user_id or 'Unknown'))}</code>",
        f"Username: {escape('@' + username) if username else 'Not available'}",
        f"Type: {escape(str(profile.get('type') or 'user'))}",
        f"Bot: {yn(profile.get('is_bot'))}",
        f"Premium: {yn(profile.get('is_premium'))}",
        f"Scam: {yn(profile.get('is_scam'))}",
        f"Fake: {yn(profile.get('is_fake'))}",
        f"Language: {escape(str(profile.get('language_code') or 'Unknown'))}",
        f"Registration: {escape(estimate.label)} ({escape(estimate.confidence)})",
        f"Source: {escape(str(profile.get('source') or 'best_available'))}",
        f"Confidence: {escape(str(profile.get('confidence') or 'medium'))}",
        "",
        f"Watermark: {escape(watermark)}",
    ]
    if profile.get("note"):
        lines.insert(-2, f"Note: {escape(str(profile['note']))}")
    return "\n".join(lines)


def owner_dashboard(stats: dict[str, Any], settings: dict[str, Any]) -> str:
    maintenance = "ON" if settings.get("maintenance_enabled") else "OFF"
    force = "ON" if settings.get("force_join_enabled") else "OFF"
    return "\n".join(
        [
            "<b>Owner Panel</b>",
            f"Users: <code>{stats.get('users', 0)}</code>",
            f"Admins: <code>{stats.get('admins', 0)}</code>",
            f"Banned: <code>{stats.get('banned', 0)}</code>",
            f"Cached lookups: <code>{stats.get('cache', 0)}</code>",
            f"Maintenance: <code>{maintenance}</code>",
            f"Force join: <code>{force}</code>",
        ]
    )
