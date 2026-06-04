import os

from userinfobot.config import load_settings


def test_load_settings_minimum_env(monkeypatch):
    monkeypatch.setenv("BOT_TOKEN", "token")
    monkeypatch.setenv("ADMIN_IDS", "1,2")
    monkeypatch.setenv("MONGODB_URI", "mongodb://localhost:27017")
    monkeypatch.delenv("PUBLIC_URL", raising=False)

    settings = load_settings()

    assert settings.admin_ids == (1, 2)
    assert settings.support_link == "https://t.me/its_Xyron"
    assert settings.public_url == ""
    assert settings.user_rate_limit_per_minute == 30
    assert settings.seen_write_min_seconds == 300
