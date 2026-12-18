"""Конфигурация доступа к YouTrack.

Читает YOUTRACK_BASE_URL и YOUTRACK_TOKEN из .env (как остальные пакеты проекта).
При отсутствии ключей — интерактивный первый запуск с вопросом, как в ai_console.config.
"""

import os
from getpass import getpass

from dotenv import load_dotenv, set_key

ENV_FILE = ".env"

REQUIRED = ["YOUTRACK_BASE_URL", "YOUTRACK_TOKEN"]

# human-readable prompts for the interactive first-run wizard
_PROMPTS = {
    "YOUTRACK_BASE_URL": "Адрес YouTrack (например https://youtrack.example.com): ",
    "YOUTRACK_TOKEN": "Токен (ввод не отображается): ",
}


class YoutrackConfigError(RuntimeError):
    """Ошибка настройки доступа к YouTrack."""


def _prompt_value(key):
    label = _PROMPTS[key]
    try:
        if key == "YOUTRACK_TOKEN":
            return getpass(label).strip()
        return input(label).strip()
    except (EOFError, KeyboardInterrupt):
        raise SystemExit("Отменено — данные не введены.")


def ensure_youtrack_config():
    """Загружает .env и при необходимости интерактивно заполняет недостающие ключи."""
    load_dotenv(ENV_FILE)
    missing = [k for k in REQUIRED if not os.getenv(k)]
    if not missing:
        return
    print("Заполните недостающие данные YouTrack:")
    for k in missing:
        v = _prompt_value(k)
        if not v:
            raise SystemExit(f"Невозможно продолжить: введённое значение для {k} пустое.")
        set_key(ENV_FILE, k, v)
        os.environ[k] = v  # make it visible to the current process immediately
    print("Данные сохранены в .env")


def get_youtrack_config():
    """Возвращает (base_url, token) из переменных окружения. Без интерактивных вопросов."""
    load_dotenv(ENV_FILE)
    base_url = os.getenv("YOUTRACK_BASE_URL")
    token = os.getenv("YOUTRACK_TOKEN")
    if not base_url or not token:
        raise YoutrackConfigError(
            "Не заданы YOUTRACK_BASE_URL / YOUTRACK_TOKEN. "
            "Добавьте их в .env или запустите ai-youtrack с интерактивной настройкой."
        )
    return base_url.rstrip("/"), token
