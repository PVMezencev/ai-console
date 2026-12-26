"""Конфигурация доступа к Nextcloud Talk.

Читает NEXTCLOUD_URL, NEXTCLOUD_API_USER и NEXTCLOUD_API_PASSWORD из .env
(как остальные пакеты проекта). При отсутствии ключей — интерактивный первый
запуск с вопросом, как в пакете YouTrack.
"""

import os
from getpass import getpass

from dotenv import load_dotenv, set_key

ENV_FILE = ".env"

REQUIRED = ["NEXTCLOUD_URL", "NEXTCLOUD_API_USER", "NEXTCLOUD_API_PASSWORD"]

_PROMPTS = {
    "NEXTCLOUD_URL": "Адрес Nextcloud (например https://nextcloud.example.com): ",
    "NEXTCLOUD_API_USER": "Имя пользователя: ",
    "NEXTCLOUD_API_PASSWORD": "Пароль / токен приложения (ввод не отображается): ",
}


class NextcloudConfigError(RuntimeError):
    """Ошибка настройки доступа к Nextcloud."""


def _prompt_value(key):
    label = _PROMPTS[key]
    try:
        if key == "NEXTCLOUD_API_PASSWORD":
            return getpass(label).strip()
        return input(label).strip()
    except (EOFError, KeyboardInterrupt):
        raise SystemExit("Отменено — данные не введены.")


def ensure_nextcloud_config():
    """Загружает .env и при необходимости интерактивно заполняет недостающие ключи."""
    load_dotenv(ENV_FILE)
    missing = [k for k in REQUIRED if not os.getenv(k)]
    if not missing:
        return
    print("Заполните недостающие данные Nextcloud:")
    for k in missing:
        v = _prompt_value(k)
        if not v:
            raise SystemExit(f"Невозможно продолжить: введённое значение для {k} пустое.")
        set_key(ENV_FILE, k, v)
        os.environ[k] = v  # make it visible to the current process immediately
    print("Данные сохранены в .env")


def get_nextcloud_config():
    """Возвращает (base_url, username, password) из переменных окружения. Без интерактивных вопросов."""
    load_dotenv(ENV_FILE)
    base_url = os.getenv("NEXTCLOUD_URL")
    username = os.getenv("NEXTCLOUD_API_USER")
    password = os.getenv("NEXTCLOUD_API_PASSWORD")
    if not base_url or not username or not password:
        raise NextcloudConfigError(
            "Не заданы NEXTCLOUD_URL / NEXTCLOUD_API_USER / NEXTCLOUD_API_PASSWORD. "
            "Добавьте их в .env (адрес сервера и учётные данные пользователя с правом чтения/отправки в Talk)."
        )
    return base_url.rstrip("/"), username, password
