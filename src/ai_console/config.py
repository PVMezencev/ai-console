import os
from getpass import getpass
from dotenv import load_dotenv, set_key

ENV_FILE = ".env"

REQUIRED = ["IMAP_HOST", "IMAP_PORT", "IMAP_USER", "IMAP_PASSWORD", "LLM_HOST", "LLM_API_KEY"]

# human-readable prompt for the interactive first-run wizard
_PROMPTS = {
    "IMAP_HOST": "IMAP-сервер (например imap.gmail.com): ",
    "IMAP_PORT": "Порт (993): ",
    "IMAP_USER": "Адрес почты: ",
    "IMAP_PASSWORD": "Пароль / пароль приложения (ввод не отображается): ",
    "LLM_HOST": "Адрес LLM: ",
    "LLM_API_KEY": "Ключ доступа к LLM (ввод не отображается): ",
}


def _prompt_value(key):
    label = _PROMPTS[key]
    try:
        if key in ("IMAP_PASSWORD", "LLM_API_KEY"):
            return getpass(label).strip()
        if key == "IMAP_PORT":
            return input(label).strip() or "993"
        return input(label).strip()
    except (EOFError, KeyboardInterrupt):
        raise SystemExit("Отменено — данные не введены.")


def _ensure_keys(keys):
    load_dotenv(ENV_FILE)
    missing = [k for k in keys if not os.getenv(k)]
    if not missing:
        return
    print("Заполните недостающие данные:")
    for k in missing:
        v = _prompt_value(k)
        if not v:
            raise SystemExit(f"Невозможно продолжить: введённое значение для {k} пустое.")
        set_key(ENV_FILE, k, v)
        os.environ[k] = v  # make it visible to the current process immediately
    print("Данные сохранены в .env")


def ensure_imap_config():
    _ensure_keys(REQUIRED)


def ensure_llm_config():
    _ensure_keys(["LLM_HOST", "LLM_API_KEY"])
