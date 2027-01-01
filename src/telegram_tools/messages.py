"""Чистая логика над диалогами и сообщениями Telegram (без сети).

Функции принимают и возвращают простые словари/строки. Форматы:

dialog:
  {chat_id, chat_type, title, username, unread, top_message_id,
   last_message_date, last_message_text, unread_mentions}

message:
  {id, date, text, outgoing, from_user_id, from_user_name, has_media, has_text}
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable


def chat_icon(chat_type: str | None) -> str:
    return {
        "private": "👤",
        "bot": "🤖",
        "group": "👥",
        "supergroup": "👥",
        "channel": "📢",
        "forum": "💬",
        "direct": "🎯",
    }.get(str(chat_type or "").lower(), "💬")


def display_name(chat: dict | None) -> str:
    """Отображаемое имя диалога."""
    if not chat:
        return "Диалог"
    title = (chat.get("title") or "").strip()
    if title:
        return title
    username = (chat.get("username") or "").strip()
    if username:
        return f"@{username}"
    return f"Диалог {chat.get('chat_id')}"


def message_snippet(text: Any, max_chars: int = 120) -> str:
    """Свернуть текст в одну строку и обрезать."""
    if text is None:
        return ""
    collapsed = " ".join(str(text).split())
    if not collapsed:
        return ""
    if len(collapsed) <= max_chars:
        return collapsed
    return collapsed[: max_chars - 1] + "…"


def format_time_value(value: Any) -> str:
    """datetime/str -> '%d.%m %H:%M'; без парса — как есть."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%d.%m %H:%M")
    text = str(value).strip()
    if not text:
        return ""
    try:
        dt = datetime.fromisoformat(text)
        return dt.strftime("%d.%m %H:%M")
    except ValueError:
        return text[:16]


def resolve_chat(
    dialogs: list[dict],
    ref: str,
) -> tuple[dict | None, str | None]:
    """Найти диалог по ref. Возвращает (dialog, error)."""
    ref = (ref or "").strip()
    if not ref:
        return None, "Не передан диалог (имя или chat_id)."

    if ref.isdigit():
        digits = int(ref)
        # 1) точное совпадение chat_id (по строкам и числам)
        by_id = [d for d in dialogs if d.get("chat_id") == digits]
        if len(by_id) == 1:
            return by_id[0], None
        # 2) 1-based номер в показанном списке
        if 1 <= digits <= len(dialogs):
            return dialogs[digits - 1], None
        return None, f"Диалог с id {ref} не найден (в списке {len(dialogs)})."

    # 3) подстрочный поиск по имени или username
    needle = ref.casefold()
    matches = [
        d for d in dialogs
        if needle in display_name(d).casefold()
        or needle in (f"@{d.get('username')}" if d.get("username") else "").casefold()
        or needle in (d.get("username") or "").casefold()
    ]
    if len(matches) == 1:
        return matches[0], None
    if len(matches) > 1:
        candidates = ", ".join(f"{display_name(d)} (id {d.get('chat_id')})" for d in matches[:10])
        return None, f"Неоднозначный диалог «{ref}». Кандидаты: {candidates}"
    names = ", ".join(display_name(d) for d in dialogs[:10])
    return None, f"Диалог не найден: «{ref}». Доступные: {names}"


def format_message_line(msg: dict, me_id: int | None = None) -> str:
    """'14.05 12:33 Вы: текст' / '… <имя>: текст'."""
    date = format_time_value(msg.get("date"))
    text = message_snippet(msg.get("text"), 200)
    if not text:
        if not msg.get("has_media"):
            return ""
        text = "[вложение]"
    if msg.get("outgoing"):
        who = "Вы"
    else:
        from_id = msg.get("from_user_id")
        if from_id is not None and me_id is not None and int(from_id) == int(me_id):
            who = "Вы"
        else:
            who = msg.get("from_user_name") or "Пользователь"
    prefix = f"{date} " if date else ""
    return f"{prefix}{who}: {text}"
