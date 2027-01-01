"""Инструменты для чат-агента: чтение и отправка сообщений в Telegram.

Поверх kurigram (async MTProto-клиент). Асинхронный клиент вызывается из
sync-инструментов через asyncio.run.
"""

from __future__ import annotations

import asyncio
from typing import Optional

from langchain_core.tools import tool

from telegram_tools.client import list_dialogs as _async_list_dialogs
from telegram_tools.client import read_messages as _async_read_messages
from telegram_tools.client import send_message as _async_send_message
from telegram_tools.config import NOT_CONFIGURED, get_telegram_config
from telegram_tools.messages import (
    chat_icon,
    display_name,
    format_message_line,
    resolve_chat,
)


def _run(coro):
    return asyncio.run(coro)


@tool
def telegram_list_dialogs(limit: int = 20) -> str:
    """Список диалогов в Telegram (имена и id — чтобы указать диалог в других инструментах).

    Используй, когда пользователь просит:
    - что нового в Telegram / что прислали / перечислить диалоги;
    - выбрать диалог по имени для дальнейшего чтения или отправки.

    Параметры:
    - limit (число, по умолчанию 20) — сколько диалогов показать.
    """
    cfg = get_telegram_config()
    if cfg is None:
        return NOT_CONFIGURED
    try:
        limit = max(1, min(int(limit), 50))
    except (TypeError, ValueError):
        limit = 20

    result = _run(_async_list_dialogs(cfg, limit=limit))
    if "error" in result:
        return f"❌ {result['error']}"
    dialogs = result.get("dialogs", [])
    if not dialogs:
        return "📭 В Telegram нет диалогов."

    lines = [f"📋 Диалоги Telegram ({len(dialogs)}):"]
    for index, dialog in enumerate(dialogs, start=1):
        icon = chat_icon(dialog.get("chat_type"))
        name = display_name(dialog)
        parts = [f"[{index}] {icon} {name} (id {dialog.get('chat_id')})"]
        unread = dialog.get("unread") or 0
        if unread > 0:
            parts.append(f"непрочитано: {unread}")
        date = dialog.get("last_message_date") or ""
        text = dialog.get("last_message_text") or ""
        if text:
            parts.append(f"посл.: «{text}»" if not date else f"посл. {date}: «{text}»")
        lines.append(" · ".join(parts))
    lines.append("\nДиалог указывается номером (1–N), id или именем.")
    return "\n".join(lines)


@tool
def telegram_read_messages(chat: str, count: int = 15) -> str:
    """Прочитать последние сообщения диалога в Telegram.

    Используй, когда пользователь просит:
    - прочитать/посмотреть последние сообщения в диалоге;
    - кто что написал в Telegram / прислал сообщение.

    Параметры:
    - chat (строка) — номер диалога из списка, id или имя;
    - count (число, по умолчанию 15) — сколько последних сообщений показать.

    Если имя неоднозначно, инструмент вернёт список кандидатов.
    """
    cfg = get_telegram_config()
    if cfg is None:
        return NOT_CONFIGURED
    try:
        count = max(1, min(int(count), 50))
    except (TypeError, ValueError):
        count = 15

    listing = _run(_async_list_dialogs(cfg, limit=50))
    if "error" in listing:
        return f"❌ {listing['error']}"

    dialog, error = resolve_chat(listing.get("dialogs", []), chat)
    if error:
        return f"❌ {error}"

    result = _run(_async_read_messages(cfg, dialog.get("chat_id"), count))
    if "error" in result:
        return f"❌ {result['error']}"

    messages = result.get("messages", [])
    if not messages:
        return f"💬 Диалог «{display_name(dialog)}»: нет сообщений."

    lines = [f"💬 Диалог «{display_name(dialog)}» — последние {len(messages)}:"]
    shown = False
    for msg in messages:
        line = format_message_line(msg)
        if line:
            lines.append(line)
            shown = True
    if not shown:
        return f"💬 Диалог «{display_name(dialog)}»: сообщения без текста (вложения)."
    return "\n".join(lines)


@tool
def telegram_send_message(chat: str, text: Optional[str] = None, reply_to: Optional[str] = None) -> str:
    """Отправить сообщение в диалог в Telegram.

    Используй, когда пользователь просит:
    - отправить/передать сообщение в Telegram;
    - ответить на сообщение в диалоге.

    Параметры:
    - chat (строка) — номер диалога из списка, chat_id или имя;
    - text (строка) — текст сообщения. Если не указан сразу, инструмент вернёт
      запрос уточнения — спроси пользователя и передайте текст.
    - reply_to (строка, опционально) — id сообщения, на который отвечаем.
    """
    cfg = get_telegram_config()
    if cfg is None:
        return NOT_CONFIGURED
    text = (text or "").strip()

    listing = _run(_async_list_dialogs(cfg, limit=50))
    if "error" in listing:
        return f"❌ {listing['error']}"

    dialog, error = resolve_chat(listing.get("dialogs", []), chat)
    if error:
        return f"❌ {error}"

    if not text:
        return (
            f"⚠️ Какой текст отправить? (Диалог: «{display_name(dialog)}»)\n"
            "Спросите пользователя и передайте текст в параметр text."
        )

    reply_to_id = None
    if reply_to is not None:
        digits = str(reply_to).strip()
        if digits.isdigit():
            reply_to_id = int(digits)
        else:
            return f"❌ reply_to должен быть числовым id сообщения (получен: «{reply_to}»)."

    result = _run(_async_send_message(cfg, dialog.get("chat_id"), text, reply_to_id))
    if "error" in result:
        return f"❌ Не удалось отправить: {result['error']}"
    message_id = result.get("message_id")
    return f"✅ Сообщение отправлено в диалог «{display_name(dialog)}» (message_id {message_id})."


TELEGRAM_TOOLS = [telegram_list_dialogs, telegram_read_messages, telegram_send_message]
