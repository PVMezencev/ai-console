"""email_tools — конвейер обработки почты + отправка ответов и новых писем."""

from email_tools.fetch import graph_email_read_build, read_unread_emails
from email_tools.reply import reply_to_email, REPLY_TOOLS
from email_tools.new_message import send_email, NEW_EMAIL_TOOLS

__all__ = [
    "graph_email_read_build",
    "read_unread_emails",
    "reply_to_email",
    "REPLY_TOOLS",
    "send_email",
    "NEW_EMAIL_TOOLS",
]
