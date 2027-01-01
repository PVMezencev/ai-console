"""Конфигурация VK-аккаунта.

Аутентификация — через веб-cookies (p + remixsid), что рекомендовано для
личных аккаунтов, либо через статичный токен VK API. Оба параметра можно
задать одновременно (библиотека переберёт источники по очереди).

Переменные окружения:
- VK_COOKIES_JSON: путь к JSON-файлу (vkqr-формат: {"cookies": [{...}]}) или
  inline-JSON той же структуры / простой объект {"p": "...", "remixsid": "..."};
- VK_TOKEN: статичный токен VK API;
- VK_TIMEOUT: таймаут ожидания ответа в секундах (по умолчанию 30).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

DEFAULT_TIMEOUT = 30.0


@dataclass(frozen=True)
class VkConfig:
    token: str | None = None
    cookie_raw: str | None = None
    timeout: float = DEFAULT_TIMEOUT

    @property
    def has_credentials(self) -> bool:
        return bool(self.token or self.cookie_raw)

    def parse_cookies_payload(self):
        """Возвращает словаре/список словарей (inline-JSON) или путь (str)."""
        raw = (self.cookie_raw or "").strip()
        if not raw:
            return None
        if raw.startswith("{") or raw.startswith("["):
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return raw  # не JSON — трактуем как путь к файлу
        return raw


NOT_CONFIGURED = (
    "❌ VK-аккаунт не настроен. Задайте в .env (можно оба):\n"
    "   VK_COOKIES_JSON = путь к JSON (vkqr-формат: {\"cookies\": [{...}]}),\n"
    "                     или inline-JSON {\"p\": \"...\", \"remixsid\": \"...\"}\n"
    "   VK_TOKEN = статичный токен VK API\n"
    "   VK_TIMEOUT = таймаут ответа в секундах (по умолчанию 30)\n"
    "Cookies можно получить разово из браузера (F12 → Application → Cookies). "
    "Код НЕ входит в репозиторий."
)


def get_vk_config() -> VkConfig | None:
    """Возвращает конфигурацию или None, если ничего не задано."""
    token = (os.getenv("VK_TOKEN") or "").strip() or None
    cookie_raw = (os.getenv("VK_COOKIES_JSON") or "").strip() or None
    if not token and not cookie_raw:
        return None
    return VkConfig(token=token, cookie_raw=cookie_raw, timeout=_parse_timeout())


def _parse_timeout() -> float:
    raw = (os.getenv("VK_TIMEOUT") or "").strip()
    if not raw:
        return DEFAULT_TIMEOUT
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_TIMEOUT
    return value if value > 0 else DEFAULT_TIMEOUT
