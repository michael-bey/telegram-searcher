import os
from dataclasses import dataclass
from typing import Optional

from dotenv import load_dotenv


@dataclass
class Settings:
    telegram_api_id: int
    telegram_api_hash: str
    telegram_phone: Optional[str]
    telegram_session: str
    alert_chat: str
    search_interval_min: int
    jitter_sec: int
    request_delay_ms: int
    log_level: str = "INFO"


def load_settings() -> Settings:
    load_dotenv()

    api_id_str = os.getenv("TELEGRAM_API_ID")
    api_hash = os.getenv("TELEGRAM_API_HASH")

    if not api_id_str or not api_hash:
        raise RuntimeError("TELEGRAM_API_ID and TELEGRAM_API_HASH are required.")

    telegram_session = os.getenv("TELEGRAM_SESSION", "./data/session")
    alert_chat = os.getenv("ALERT_CHAT") or ""
    telegram_phone = os.getenv("TELEGRAM_PHONE")

    search_interval_min = int(os.getenv("SEARCH_INTERVAL_MIN", "60"))
    jitter_sec = int(os.getenv("JITTER_SEC", "120"))
    # Default to 3 seconds between searches to respect Telegram rate limits
    request_delay_ms = int(os.getenv("REQUEST_DELAY_MS", "3000"))
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()

    return Settings(
        telegram_api_id=int(api_id_str),
        telegram_api_hash=api_hash,
        telegram_phone=telegram_phone,
        telegram_session=telegram_session,
        alert_chat=alert_chat,
        search_interval_min=search_interval_min,
        jitter_sec=jitter_sec,
        request_delay_ms=request_delay_ms,
        log_level=log_level,
    )


