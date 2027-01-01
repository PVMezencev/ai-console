"""telegram_tools — чтение и отправка сообщений в Telegram (через kurigram)."""

from telegram_tools.tools import (
    TELEGRAM_TOOLS,
    telegram_list_dialogs,
    telegram_read_messages,
    telegram_send_message,
)

__all__ = [
    "TELEGRAM_TOOLS",
    "telegram_list_dialogs",
    "telegram_read_messages",
    "telegram_send_message",
]
