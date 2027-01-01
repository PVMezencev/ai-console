"""Инструменты для чат-агента: чтение и отправка сообщений VK.

Поверх vkx (клиент VK API с веб-auth через cookies / статичный токен).
Асинхронный клиент вызывается из sync-инструментов через asyncio.run.
"""

from __future__ import annotations

import asyncio
from typing import Optional

from langchain_core.tools import tool

from vk_tools.client import list_conversations as _async_list_conversations
from vk_tools.client import read_messages as _async_read_messages
from vk_tools.client import send_message as _async_send_message
from vk_tools.config import NOT_CONFIGURED, get_vk_config
from vk_tools.messages import (
    conversation_icon,
    display_name,
    format_message_line,
    message_snippet,
    resolve_conversation,
)


def _run(coro):
    return asyncio.run(coro)


@tool
def vk_list_conversations(limit: int = 20) -> str:
    """Список диалогов в VK (имена и peer_id — чтобы указать диалог в других инструментах).

    Используй, когда пользователь просит:
    - что нового в VK / что прислали / перечислить диалоги;
    - выбрать диалог по имени для дальнейшего чтения или отправки.

    Параметры:
    - limit (число, по умолчанию 20) — сколько диалогов показать.
    """
    cfg = get_vk_config()
    if cfg is None:
        return NOT_CONFIGURED
    try:
        limit = max(1, min(int(limit), 50))
    except (TypeError, ValueError):
        limit = 20

    result = _run(_async_list_conversations(cfg, limit=limit))
    if "error" in result:
        return f"❌ {result['error']}"
    conversations = result.get("conversations", [])
    if not conversations:
        return "📭 В VK нет диалогов."

    lines = [f"📋 Диалоги VK ({len(conversations)}):"]
    for index, conv in enumerate(conversations, start=1):
        icon = conversation_icon(conv.get("peer_type"))
        name = display_name(conv)
        parts = [f"[{index}] {icon} {name} (peer_id {conv.get('peer_id')})"]
        unread = conv.get("unread_count") or 0
        if unread > 0:
            parts.append(f"непрочитано: {unread}")
        date = conv.get("last_message_date") or ""
        text = conv.get("last_message_text") or ""
        if text:
            parts.append(f"посл.: «{text}»" if not date else f"посл. {date}: «{text}»")
        lines.append(" · ".join(parts))
    lines.append("\nДиалог указывается номером (1–N), peer_id или именем.")
    return "\n".join(lines)


@tool
def vk_read_messages(conversation: str, count: int = 15) -> str:
    """Прочитать последние сообщения диалога в VK.

    Используй, когда пользователь просит:
    - прочитать/посмотреть последние сообщения в диалоге;
    - кто что написал в VK / прислал сообщение.

    Параметры:
    - conversation (строка) — номер диалога из списка, peer_id или имя;
    - count (число, по умолчанию 15) — сколько последних сообщений показать.

    Если имя неоднозначно, инструмент вернёт список кандидатов.
    """
    cfg = get_vk_config()
    if cfg is None:
        return NOT_CONFIGURED
    try:
        count = max(1, min(int(count), 50))
    except (TypeError, ValueError):
        count = 15

    listing = _run(_async_list_conversations(cfg, limit=50))
    if "error" in listing:
        return f"❌ {listing['error']}"

    conv, error = resolve_conversation(listing.get("conversations", []), conversation)
    if error:
        return f"❌ {error}"

    result = _run(_async_read_messages(cfg, conv.get("peer_id"), count))
    if "error" in result:
        return f"❌ {result['error']}"

    messages = result.get("messages", [])
    if not messages:
        return f"💬 Диалог «{display_name(conv)}»: нет сообщений."

    sender_names = result.get("sender_names", {})
    me_id = result.get("me_id")
    lines = [f"💬 Диалог «{display_name(conv)}» — последние {len(messages)}:"]
    shown = False
    for msg in messages:
        line = format_message_line(msg, sender_names, me_id)
        if line:
            lines.append(line)
            shown = True
    if not shown:
        return f"💬 Диалог «{display_name(conv)}»: сообщения без текста (вложения)."
    return "\n".join(lines)


@tool
def vk_send_message(conversation: str, text: Optional[str] = None, reply_to: Optional[str] = None) -> str:
    """Отправить сообщение в диалог в VK.

    Используй, когда пользователь просит:
    - отправить/прочитать сообщение в VK;
    - ответить на сообщение в диалоге.

    Параметры:
    - conversation (строка) — номер диалога из списка, peer_id или имя;
    - text (строка) — текст сообщения. Если не указан сразу, инструмент вернёт
      запрос уточнения — спроси пользователя и передайте текст.
    - reply_to (строка, опционально) — id сообщения, на который отвечаем.
    """
    cfg = get_vk_config()
    if cfg is None:
        return NOT_CONFIGURED
    text = (text or "").strip()

    listing = _run(_async_list_conversations(cfg, limit=50))
    if "error" in listing:
        return f"❌ {listing['error']}"

    conv, error = resolve_conversation(listing.get("conversations", []), conversation)
    if error:
        return f"❌ {error}"

    if not text:
        return (
            f"⚠️ Какой текст отправить? (Диалог: «{display_name(conv)}»)\n"
            "Спросите пользователя и передайте текст в параметр text."
        )

    reply_int = None
    if reply_to is not None:
        digits = str(reply_to).strip()
        if digits.isdigit():
            reply_int = int(digits)
        else:
            return f"❌ reply_to должен быть числовым id сообщения (получен: «{reply_to}»)."

    result = _run(_async_send_message(cfg, conv.get("peer_id"), text, reply_int))
    if "error" in result:
        return f"❌ Не удалось отправить: {result['error']}"
    message_id = result.get("message_id")
    return f"✅ Сообщение отправлено в диалог «{display_name(conv)}» (message_id {message_id})."


VK_TOOLS = [vk_list_conversations, vk_read_messages, vk_send_message]
