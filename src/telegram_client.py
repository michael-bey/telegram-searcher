from typing import Optional

from telethon import TelegramClient

from .config import Settings


def create_client(settings: Settings) -> TelegramClient:
    client = TelegramClient(
        session=settings.telegram_session,
        api_id=settings.telegram_api_id,
        api_hash=settings.telegram_api_hash,
    )
    return client


