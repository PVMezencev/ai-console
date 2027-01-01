"""Чистая логика над диалогами и сообщениями VK (без сети).

Функции принимают и возвращают простые словари/строки. Форматы:

conversation:
  {peer_id, peer_type, local_id, unread_count, name, last_message_id,
   last_message_text, last_message_date}

message:
  {id, conversation_message_id, from_id, text, date, out, peer_id,
   deleted, important}
"""

from __future__ import annotations

from datetime import datetime
from typing import Any


def conversation_icon(peer_type: str | None) -> str:
    return {
        "user": "👤",
        "chat": "👥",
        "group": "📢",
        "email": "📧",
    }.get((peer_type or "").lower(), "💬")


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


def message_snippet(text: Any, max_chars: int = 120) -> str:
    """Свернуть текст в одну строку и обрезать."""
    collapsed = " ".join(str(text or "").split())
    if not collapsed:
        return ""
    if len(collapsed) <= max_chars:
        return collapsed
    return collapsed[: max_chars - 1] + "…"


def display_name(conv: dict) -> str:
    """Отображаемое имя диалога."""
    name = (conv.get("name") or "").strip()
    if name:
        return name
    ptype = (conv.get("peer_type") or "").lower()
    local_id = conv.get("local_id")
    peer_id = conv.get("peer_id")
    if ptype == "chat":
        chat_id = local_id if local_id is not None else (peer_id - 2_000_000_000 if peer_id else None)
        return f"Чат {chat_id}" if chat_id is not None else "Чат"
    if ptype == "group":
        gid = -peer_id if isinstance(peer_id, int) and peer_id < 0 else peer_id
        return f"Сообщество {gid}" if gid is not None else "Сообщество"
    if ptype == "user":
        return f"Пользователь {peer_id}" if peer_id else "Пользователь"
    return f"Диалог {peer_id}" if peer_id else "Диалог"


def resolve_conversation(
    conversations: list[dict],
    ref: str,
) -> tuple[dict | None, str | None]:
    """Найти диалог по ref. Возвращает (conversation, error)."""
    ref = (ref or "").strip()
    if not ref:
        return None, "Не передан диалог (имя или peer_id)."

    if ref.isdigit():
        digits = int(ref)
        # 1) точное совпадение peer_id
        by_peer = [c for c in conversations if c.get("peer_id") == digits]
        if len(by_peer) == 1:
            return by_peer[0], None
        # 2) точное совпадение локального id (chat id/group id)
        by_local = [c for c in conversations if c.get("local_id") == digits]
        if len(by_local) == 1:
            return by_local[0], None
        # 3) 1-based номер в показанном списке
        if 1 <= digits <= len(conversations):
            return conversations[digits - 1], None
        return None, f"Диалог с id {ref} не найден (в списке {len(conversations)})."

    # 3) подстрочный поиск по имени
    needle = ref.casefold()
    matches = [c for c in conversations if needle in display_name(c).casefold()]
    if len(matches) == 1:
        return matches[0], None
    if len(matches) > 1:
        candidates = ", ".join(f"{display_name(c)} (peer_id {c.get('peer_id')})" for c in matches[:10])
        return None, f"Неоднозначный диалог «{ref}». Кандидаты: {candidates}"
    names = ", ".join(display_name(c) for c in conversations[:10])
    return None, f"Диалог не найден: «{ref}». Доступные: {names}"


def format_message_line(msg: dict, sender_names: dict, me_id: int | None) -> str:
    """'14.05 12:33 Вы: текст' / '… <имя>: текст'."""
    date = format_time_value(msg.get("date"))
    text = message_snippet(msg.get("text"), 200)
    if msg.get("deleted"):
        text = "[удалено]"
    elif not text:
        return ""
    if msg.get("out"):
        who = "Вы"
    else:
        from_id = msg.get("from_id")
        if from_id is not None and me_id is not None and int(from_id) == int(me_id):
            who = "Вы"
        else:
            who = sender_names.get(from_id) or f"Пользователь {from_id}"
    prefix = f"{date} " if date else ""
    return f"{prefix}{who}: {text}"


def sender_name_from_profile(profile: dict | Any) -> str | None:
    """Имя из профиля (UserFull)."""
    if isinstance(profile, dict):
        first = (profile.get("first_name") or "").strip()
        last = (profile.get("last_name") or "").strip()
        domain = (profile.get("domain") or "").strip()
    else:
        first = (getattr(profile, "first_name", None) or "").strip()
        last = (getattr(profile, "last_name", None) or "").strip()
        domain = (getattr(profile, "domain", None) or "").strip()
    name = " ".join(p for p in (first, last) if p)
    if name:
        return name
    if domain:
        return f"@{domain}"
    return None
