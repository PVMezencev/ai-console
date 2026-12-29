"""Конфигурация VK MAX-аккаунта.

Токен доступа (и опциональный device_id) читаются из окружения:
MAX_TOKEN (обязательный), MAX_DEVICE_ID (опциональный).
Токен выдаётся при первом входе (телефон + SMS-код) — см. README.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class MaxConfig:
    token: str
    device_id: str | None = None


def get_max_config() -> MaxConfig | None:
    """Возвращает конфигурацию или None, если токен не задан."""
    token = (os.getenv("MAX_TOKEN") or "").strip()
    if not token:
        return None
    device_id = (os.getenv("MAX_DEVICE_ID") or "").strip() or None
    return MaxConfig(token=token, device_id=device_id)


NOT_CONFIGURED = (
    "❌ MAX-аккаунт не настроен. Задайте в .env:\n"
    "   MAX_TOKEN = токен сессии VK MAX\n"
    "   MAX_DEVICE_ID = device id (опционально, от первого входа)\n"
    "Токен можно получить разово через python-max-client "
    "(телефон + SMS-код; см. README). Код НЕ входит в репозиторий."
)

LOGIN_ERROR_PREFIX = "❌ Не удалось авторизоваться в MAX:"
NETWORK_ERROR_PREFIX = "❌ Ошибка подключения к MAX:"
