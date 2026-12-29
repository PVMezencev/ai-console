"""Инструменты для чат-агента: чтение и отправка сообщений в VK MAX.

Поверх python-max-client (не входит в репозиторий по умолчанию — сделано
отдельным пакетом). Асинхронный клиент вызывается из sync-инструментов
через asyncio.run.
"""

from __future__ import annotations

import asyncio
from typing import Optional

from langchain_core.tools import tool

from max_tools.client import list_chats as _async_list_chats
from max_tools.client import read_chat as _async_read_chat
from max_tools.client import send_message_to_chat as _async_send_message
from max_tools.config import NOT_CONFIGURED, get_max_config
from max_tools.messages import (
    chat_display_name,
    filter_real_chats,
    format_message,
    list_chat_lines,
    resolve_chat,
)


def _run(coro):
    return asyncio.run(coro)


@tool
def max_list_chats(limit: int = 20) -> str:
    """Список чатов в VK MAX (имена и id — чтобы указать чат в других инструментах).

    Используй, когда пользователь просит:
    - что нового в MAX / что прислали / перечислить чаты
    - выбрать чат по имени для дальнейшего чтения или отправки
    """
    cfg = get_max_config()
    if cfg is None:
        return NOT_CONFIGURED
    limit = max(1, min(int(limit), 50))

    result = _run(_async_list_chats(cfg))
    if "error" in result:
        return f"❌ {result['error']}"
    real = filter_real_chats(result.get("chats", []))
    if not real:
        return "Нет чатов в MAX."
    lines = [f"📋 Чаты MAX ({len(real)}):"] + list_chat_lines(real, limit)
    if len(real) > limit:
        lines.append(f"…и ещё {len(real) - limit} — укажите больший limit.")
    lines.append("\nИмя или id чата — аргумент инструментов max_read_chat / max_send_message.")
    return "\n".join(lines)


@tool
def max_read_chat(chat: str, count: int = 15) -> str:
    """Прочитать последние сообщения чата в VK MAX.

    Используй, когда пользователь просит:
    - прочитать/посмотреть последние сообщения в чате или диалоге;
    - кто что написал в MAX / прислал сообщение.

    Параметры:
    - chat (строка) — имя или id чата (например, «Иван» или «123456789»);
    - count (число, по умолчанию 15) — сколько последних сообщений показать.

    Если имя неоднозначно, инструмент вернёт список кандидатов.
    """
    cfg = get_max_config()
    if cfg is None:
        return NOT_CONFIGURED
    count = max(1, min(int(count), 50))

    chats_result = _run(_async_list_chats(cfg))
    if "error" in chats_result:
        return f"❌ {chats_result['error']}"

    chat, error = resolve_chat(filter_real_chats(chats_result.get("chats", [])), chat)
    if error:
        return f"❌ {error}"

    result = _run(_async_read_chat(cfg, chat.get("id"), count))
    if "error" in result:
        return f"❌ {result['error']}"

    messages = result.get("messages", [])
    if not messages:
        return f"💬 Чат «{chat_display_name(chat)}»: нет сообщений."

    sender_names = result.get("sender_names", {})
    shown = [m for m in messages if (m.get("text") or "").strip()]
    if not shown:
        return f"💬 Чат «{chat_display_name(chat)}»: сообщения без текста (вложения) — текст пуст."

    lines = [f"💬 Чат «{chat_display_name(chat)}» — последние {len(shown)}:"]
    for msg in shown[-count:]:
        line = format_message(msg, sender_names)
        if line:
            lines.append(line)
    if len(messages) > count:
        lines.append(f"…и ещё {len(messages) - count} скрытых.")
    return "\n".join(lines)


@tool
def max_send_message(chat: str, text: Optional[str] = None, reply_to: Optional[str] = None) -> str:
    """Отправить сообщение в чат в VK MAX.

    Используй, когда пользователь просит:
    - отправить/прочитать сообщение в MAX;
    - ответить на сообщение в чате.

    Параметры:
    - chat (строка) — имя или id чата;
    - text (строка) — текст сообщения. Если не указан сразу, инструмент вернёт
      запрос уточнения — спроси пользователя и передайте текст.
    - reply_to (строка, опционально) — id сообщения, на который отвечаем
      (например, «123456789»).
    """
    text = (text or "").strip()
    cfg = get_max_config()
    if cfg is None:
        return NOT_CONFIGURED

    chats_result = _run(_async_list_chats(cfg))
    if "error" in chats_result:
        return f"❌ {chats_result['error']}"

    chat, error = resolve_chat(filter_real_chats(chats_result.get("chats", [])), chat)
    if error:
        return f"❌ {error}"

    if not text:
        return (
            f"⚠️ Какой текст отправить? (Чат: «{chat_display_name(chat)}»)\n"
            "Спросите пользователя и передайте текст в параметр text."
        )

    result = _run(_async_send_message(cfg, chat.get("id"), text, reply_to=reply_to))
    if "error" in result:
        return f"❌ Не удалось отправить: {result['error']}"
    return f"✅ Сообщение отправлено в чат «{chat_display_name(chat)}»."


MAX_TOOLS = [max_list_chats, max_read_chat, max_send_message]
