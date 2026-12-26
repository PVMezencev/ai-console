"""Инструменты для чат-агента: Nextcloud Talk (чаты).

Чистая логика вынесена в client/summarize; `@tool`-обёртки здесь.
"""

from __future__ import annotations

from datetime import datetime

from langchain_core.tools import tool

from nextcloud_tools.client import (
    AmbiguousRoomError,
    RoomNotFoundError,
    fetch_messages,
    resolve_room,
    send_message,
)
from nextcloud_tools.config import get_nextcloud_config
from nextcloud_tools.summarize import (
    PeriodParseError,
    parse_period,
    period_description,
    polish_message,
    summarize_messages,
)


def _load_room(chat: str) -> tuple[str, str]:
    """Загружает конфиг и резолвит чат по ref → (room_token, room_title)."""
    base_url, username, password = get_nextcloud_config()
    return resolve_room(base_url, (username, password), chat)


def _auth() -> tuple:
    _, username, password = get_nextcloud_config()
    return (username, password)


@tool
def get_nextcloud_chat_summary(chat: str, since: str = "сутки") -> str:
    """Суммаризует сообщения чата Nextcloud Talk за указанный период.

    Используй этот инструмент, когда пользователь просит рассказать, что нового
    было в чате за период («что нового в чате за сутки», «подведи итог чата за
    неделю», «что обсуждалось за последние 2 часа»).

    Параметры:
    - chat — название чата или идентификатор (токен/id комнаты);
    - since — период времени (например «1 час», «сутки», «3 дня», «неделя»,
      «2 недели», «24h», «7d»; по умолчанию «сутки»).

    Инструмент только читает сообщения — маркеры прочтения не меняет.
    """
    try:
        seconds = parse_period(since)
    except PeriodParseError as exc:
        return str(exc)

    try:
        token, title = _load_room(chat)
        base_url, _, _ = get_nextcloud_config()
        messages = fetch_messages(base_url, _auth(), token)
    except RoomNotFoundError as exc:
        return str(exc)
    except AmbiguousRoomError as exc:
        return str(exc)
    except Exception as exc:
        return f"Не удалось загрузить сообщения чата «{chat}»: {exc}"

    cutoff = datetime.now().timestamp() - seconds
    period_text = period_description(seconds)
    new_messages = [m for m in messages if m["timestamp"] and m["timestamp"] >= cutoff]

    if not new_messages:
        return f"В чате «{title}» {period_text} сообщений нет."

    return summarize_messages(new_messages, period_text, title)


@tool
def send_nextcloud_chat_message(chat: str, message: str, processed: bool = False, silent: bool = False) -> str:
    """Отправляет сообщение в чат Nextcloud Talk.

    Инструмент ИЗМЕНЯЕТ данные чата — вызывай ТОЛЬКО тогда, когда пользователь
    явно просит отправить сообщение в чат, и НЕ вызывай для чтения данных.

    Параметры:
    - chat — название чата или идентификатор (токен/id комнаты);
    - message — текст сообщения, который нужно отправить;
    - processed — False (по умолчанию) — отправить сообщение строго как есть;
      True — сначала скорректировать/оформить текст через LLM (сохраняя все
      факты), затем отправить;
    - silent — True — отправить без звукового уведомления (по умолчанию False).
    """
    try:
        token, title = _load_room(chat)
        base_url, _, _ = get_nextcloud_config()
    except RoomNotFoundError as exc:
        return str(exc)
    except AmbiguousRoomError as exc:
        return str(exc)
    except Exception as exc:
        return f"Не удалось определить чат «{chat}»: {exc}"

    text = message
    if processed:
        try:
            text = polish_message(message)
        except Exception as exc:
            return f"Не удалось обработать сообщение через LLM ({exc}). Не отправлено."

    ok, msg_id, error = send_message(base_url, _auth(), token, text, silent=silent)
    if not ok:
        return f"Не удалось отправить сообщение в чат «{title}»: {error}"

    note = " (через LLM)" if processed else ""
    ref = f" (id {msg_id})" if msg_id is not None else ""
    return f"✓ Сообщение отправлено в чат «{title}»{note}{ref}: {text}"


NEXTCLOUD_TOOLS = [
    get_nextcloud_chat_summary,
    send_nextcloud_chat_message,
]
