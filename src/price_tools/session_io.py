"""Загрузка снятых веб-сессий магазинов (cookies + auth-заголовки)."""

from __future__ import annotations

import json
from pathlib import Path

from price_tools import config


class SessionError(RuntimeError):
    """Сессия отсутствует или повреждена."""


def load_session(chain: str) -> dict:
    """Читает файл сессии магазина.

    Возвращает словарь с ключами ``cookies`` (список) и ``headers`` (dict).
    Бросает SessionError, если файла нет или он некорректен.
    """
    path: Path = config.session_path(chain)
    if not path.exists():
        raise SessionError(
            f"Нет сессии «{config.CHAINS.get(chain, {}).get('label', chain)}» "
            f"(файл {path}). Снимите её: ai-prices login {chain}"
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise SessionError(f"Повреждённая сессия {path}: {e}") from e
    if not isinstance(data, dict) or "cookies" not in data:
        raise SessionError(f"Некорректный формат сессии: {path}")
    return data
