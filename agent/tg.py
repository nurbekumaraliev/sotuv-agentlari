"""Telegram shaxsiy akkauntiga ulanish (Telegram API, Telethon)."""
from telethon import TelegramClient
from telethon.sessions import StringSession

import config


def ulangan():
    return config.SESSIYA.exists() and config.SESSIYA.read_text(encoding="utf-8").strip() != ""


def yangi_mijoz(sessiya=""):
    config.env_yukla()
    api_id = config.env("TG_API_ID")
    api_hash = config.env("TG_API_HASH")
    if not api_id or not api_hash:
        raise SystemExit("❗ Telegram hali ulanmagan. Claude Code'da /sozlash buyrug'ini bering.")
    return TelegramClient(
        StringSession(sessiya), int(api_id), api_hash,
        device_model="Sotuv Agenti", system_version="1.0", app_version="1.0",
    )


def mijoz():
    if not ulangan():
        raise SystemExit("❗ Telegram hali ulanmagan. Claude Code'da /sozlash buyrug'ini bering.")
    return yangi_mijoz(config.SESSIYA.read_text(encoding="utf-8").strip())
