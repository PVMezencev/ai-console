"""Конфигурация Telegram-аккаунта.

Аутентификация — через session string (из однократного входа), не интерактивный
логин: клиент подключается в памяти (in-memory), никаких файлов сессий.

Переменные окружения:
- TELEGRAM_API_ID: api id из https://my.telegram.org (число);
- TELEGRAM_API_HASH: api hash из https://my.telegram.org (строка);
- TELEGRAM_SESSION: session string (base64, экспорт через
  ``export_session_string()`` после первого входа);
- TELEGRAM_TIMEOUT: таймаут в секундах (по умолчанию 30).
"""

from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_TIMEOUT = 30.0


@dataclass(frozen=True)
class TelegramConfig:
    api_id: int
    api_hash: str
    session: str
    timeout: float = DEFAULT_TIMEOUT


NOT_CONFIGURED = (
    "❌ Telegram-аккаунт не настроен. Задайте в .env:\n"
    "   TELEGRAM_API_ID = api id из https://my.telegram.org\n"
    "   TELEGRAM_API_HASH = api hash из https://my.telegram.org\n"
    "   TELEGRAM_SESSION = session string (экспорт через export_session_string() после первого входа)\n"
    "   TELEGRAM_TIMEOUT = таймаут в секундах (по умолчанию 30)\n"
    "Session string НЕ коммитится в репозиторий."
)


def get_telegram_config() -> TelegramConfig | None:
    """Возвращает конфигурацию или None, если чего-то не хватает."""
    raw_id = (os.getenv("TELEGRAM_API_ID") or "").strip()
    api_hash = (os.getenv("TELEGRAM_API_HASH") or "").strip()
    session = (os.getenv("TELEGRAM_SESSION") or "").strip()
    if not raw_id or not api_hash or not session:
        return None
    try:
        api_id = int(raw_id)
    except ValueError:
        return None
    return TelegramConfig(
        api_id=api_id,
        api_hash=api_hash,
        session=session,
        timeout=_parse_timeout(),
    )


def _parse_timeout() -> float:
    raw = (os.getenv("TELEGRAM_TIMEOUT") or "").strip()
    if not raw:
        return DEFAULT_TIMEOUT
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_TIMEOUT
    return value if value > 0 else DEFAULT_TIMEOUT
