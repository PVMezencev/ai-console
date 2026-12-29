"""max_tools — чтение и отправка сообщений в VK MAX (через python-max-client)."""

from max_tools.tools import MAX_TOOLS, max_list_chats, max_read_chat, max_send_message

__all__ = [
    "MAX_TOOLS",
    "max_list_chats",
    "max_read_chat",
    "max_send_message",
]
