"""nextcloud_tools — инструменты Nextcloud Talk (чаты).

Сводка новых сообщений за период (по названию/id), отправка сообщения
(строго как есть или с обработкой через LLM).
"""

from nextcloud_tools.client import (
    fetch_messages,
    list_rooms,
    resolve_room,
    send_message,
    AmbiguousRoomError,
    RoomNotFoundError,
)
from nextcloud_tools.config import (
    ensure_nextcloud_config,
    get_nextcloud_config,
    NextcloudConfigError,
)
from nextcloud_tools.summarize import (
    parse_period,
    period_description,
    summarize_messages,
    polish_message,
    PeriodParseError,
)
from nextcloud_tools.tools import NEXTCLOUD_TOOLS, get_nextcloud_chat_summary, send_nextcloud_chat_message

__all__ = [
    "get_nextcloud_chat_summary",
    "send_nextcloud_chat_message",
    "NEXTCLOUD_TOOLS",
    "fetch_messages",
    "list_rooms",
    "resolve_room",
    "send_message",
    "ensure_nextcloud_config",
    "get_nextcloud_config",
    "NextcloudConfigError",
    "AmbiguousRoomError",
    "RoomNotFoundError",
    "parse_period",
    "period_description",
    "summarize_messages",
    "polish_message",
    "PeriodParseError",
]
