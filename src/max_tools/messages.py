"""Чистая логика работы с данными VK MAX (без I/O).

Форматирование чатов/сообщений и разрешение селектора чата — без сети.
"""

from __future__ import annotations

from datetime import datetime

CHAT_TYPE_ICON = {"DIALOG": "👤", "CHAT": "👥", "CHANNEL": "📢"}


def filter_real_chats(chats: list) -> list:
    """Отфильтровывает служебные чаты (id=0 / restrictions=64)."""
    real = []
    for chat in chats or []:
        chat_id = chat.get("id", 0)
        restrictions = chat.get("restrictions", 0)
        if chat_id == 0 or restrictions == 64:
            continue
        real.append(chat)
    return real


def chat_display_name(chat: dict) -> str:
    """Человекочитаемое название чата (id как fallback, без импровизаций)."""
    title = (chat.get("title") or "").strip()
    if title:
        return title
    member = chat.get("member") or {}
    names = member.get("names") or []
    if names and names[0].get("name"):
        return names[0]["name"]
    chat_id = chat.get("id")
    return f"Чат {chat_id}" if chat_id is not None else "Чат"


def chat_icon(chat: dict) -> str:
    return CHAT_TYPE_ICON.get(chat.get("type", ""), "💭")


def list_chat_lines(chats: list, limit: int = 20) -> list[str]:
    lines = []
    for i, chat in enumerate(chats[:limit], 1):
        participants_count = chat.get("participantsCount", 0)
        participants = f" ({participants_count} участников)" if participants_count > 0 else ""
        lines.append(
            f"{i}. {chat_icon(chat)} {chat_display_name(chat)} — id={chat.get('id')} "
            f"[{chat.get('type', '?')}]{participants}"
        )
    return lines


def resolve_chat(chats: list, selector: str):
    """Разрешает чат по id или по подстроке имени.

    Возвращает (chat, error): chat — dict или None.
    """
    selector = (selector or "").strip()
    if not selector:
        return None, "Пустой селектор чата"

    digits = selector.isdigit()
    if digits:
        target = int(selector)
        for chat in chats:
            if chat.get("id") == target:
                return chat, None
        return None, f"Чат с id {target} не найден"

    needle = selector.lower()
    matches = [c for c in chats if needle in chat_display_name(c).lower()]
    if not matches:
        return None, f"Чат «{selector}» не найден в списке"
    if len(matches) == 1:
        return matches[0], None
    names = ", ".join(f"«{chat_display_name(c)}» (id={c.get('id')})" for c in matches[:5])
    return None, f"Несколько чатов по запросу «{selector}»: {names}. Укажите id или точное имя."


def format_time(ms) -> str:
    try:
        ts = int(ms) / 1000
        return datetime.fromtimestamp(ts).strftime("%d.%m %H:%M")
    except Exception:
        return "??:??"


def format_message(msg: dict, sender_names: dict | None = None, max_text: int = 300) -> str:
    text = (msg.get("text") or "").strip()
    if not text:
        return ""
    if len(text) > max_text:
        text = text[:max_text] + " …"
    sender_id = msg.get("sender")
    name = ""
    if sender_names and sender_id and sender_id in sender_names:
        name = sender_names[sender_id]
    elif sender_id:
        name = f"User {sender_id}"
    else:
        name = "Unknown"
    return f"[{format_time(msg.get('time', 0))}] {name}: {text}"


def collect_sender_ids(messages: list) -> list:
    ids = set()
    for msg in messages:
        sender_id = msg.get("sender")
        if sender_id:
            ids.add(sender_id)
    return list(ids)


def sender_names_from_response(response: dict) -> dict:
    """Парсит ответ resolve_users: {id: имя}."""
    if not (isinstance(response, dict) and "payload" in response):
        return {}
    contacts = response.get("payload", {}).get("contacts", [])
    names = {}
    for contact in contacts:
        contact_id = contact.get("id")
        if not contact_id:
            continue
        contact_names = contact.get("names", [])
        if contact_names:
            name = contact_names[0].get("name")
            if name:
                names[contact_id] = name
    return names
