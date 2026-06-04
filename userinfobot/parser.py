from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum


class TargetKind(StrEnum):
    USER_ID = "user_id"
    USERNAME = "username"
    LINK = "link"
    REPLY = "reply"
    FORWARD = "forward"
    SHARED_USER = "shared_user"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class TargetQuery:
    kind: TargetKind
    value: str | int | None
    raw: str


USERNAME_RE = re.compile(r"(?:^|\s)@?([A-Za-z][A-Za-z0-9_]{4,31})(?:\s|$)")
TG_LINK_RE = re.compile(r"(?:https?://)?t\.me/([A-Za-z][A-Za-z0-9_]{4,31})", re.IGNORECASE)
TG_USER_LINK_RE = re.compile(r"tg://user\?id=(\d{4,12})", re.IGNORECASE)
USER_ID_RE = re.compile(r"(?<!\d)(\d{4,12})(?!\d)")


def normalize_username(value: str) -> str:
    return value.strip().lstrip("@").split("?")[0].split("/")[0]


def parse_text_target(text: str | None) -> TargetQuery:
    raw = (text or "").strip()
    if not raw:
        return TargetQuery(TargetKind.UNKNOWN, None, "")

    user_link = TG_USER_LINK_RE.search(raw)
    if user_link:
        return TargetQuery(TargetKind.USER_ID, int(user_link.group(1)), raw)

    tg_link = TG_LINK_RE.search(raw)
    if tg_link:
        return TargetQuery(TargetKind.USERNAME, normalize_username(tg_link.group(1)), raw)

    user_id = USER_ID_RE.search(raw)
    if user_id:
        return TargetQuery(TargetKind.USER_ID, int(user_id.group(1)), raw)

    if raw.startswith("@"):
        username = normalize_username(raw)
        if 5 <= len(username) <= 32:
            return TargetQuery(TargetKind.USERNAME, username, raw)

    username = USERNAME_RE.search(raw)
    if username and (" " not in raw.strip() or raw.lower().startswith(("user ", "info ", "check "))):
        return TargetQuery(TargetKind.USERNAME, normalize_username(username.group(1)), raw)

    return TargetQuery(TargetKind.UNKNOWN, None, raw)
