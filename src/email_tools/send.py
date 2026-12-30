"""SMTP: отправка почты через smtplib.

Чистая логика вынесена сюда; сборка ответа — `build_reply_message`.
Конфигурация читается из окружения (см. .env / .env.example):
SMTP_HOST, SMTP_PORT (по умолчанию 587), SMTP_USER, SMTP_PASSWORD,
SMTP_USE_SSL («true»/«1»/«yes» → SSL вместо STARTTLS),
SMTP_FROM (адрес отправителя; по умолчанию = SMTP_USER).
"""

from __future__ import annotations

import os
import re
import smtplib
from email.message import EmailMessage
from email.utils import formatdate

RE_RE = re.compile(r"^re:\s*", re.IGNORECASE)


def get_smtp_config():
    """Читает SMTP-конфигурацию из окружения. Возвращает None, если не настроено."""
    host = (os.getenv("SMTP_HOST") or "").strip()
    if not host:
        return None
    user = (os.getenv("SMTP_USER") or "").strip()
    password = (os.getenv("SMTP_PASSWORD") or "")
    if not user or not password:
        return None
    raw_port = (os.getenv("SMTP_PORT") or "").strip()
    try:
        port = int(raw_port or "587")
    except ValueError:
        port = 587
    use_ssl = (os.getenv("SMTP_USE_SSL") or "").strip().lower() in ("1", "true", "yes", "on")
    from_addr = (os.getenv("SMTP_FROM") or "").strip() or user
    return {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "use_ssl": use_ssl,
        "from_addr": from_addr,
    }


def _quote_original(original: dict, max_chars: int = 1500) -> str:
    """Собирает цитату исходного письма (с честным сокращением)."""
    sender = original.get("sender") or "(неизвестный отправитель)"
    date = original.get("date") or "?"
    lines = [f"— {sender}, {date}:"]
    body = (original.get("body") or "").strip()
    if not body:
        lines.append("> (пустое тело)")
        return "\n".join(lines)
    if len(body) > max_chars:
        body = body[:max_chars] + "\n> …"
    for line in body.splitlines():
        lines.append(f"> {line}" if line.strip() else ">")
    return "\n".join(lines)


def build_reply_message(original: dict, text: str, from_addr: str) -> EmailMessage:
    """Собирает письмо-ответ на исходное (без отправки).

    original — dict с ключами: subject, sender, date, message_id, body.
    from_addr — адрес отправителя (SMTP_FROM или SMTP_USER).
    """
    msg = EmailMessage()
    subject = (original.get("subject") or "(без темы)").strip()
    subject_clean = RE_RE.sub("", subject).strip() or subject
    msg["Subject"] = f"Re: {subject_clean}"
    msg["From"] = from_addr
    msg["To"] = original.get("sender") or ""
    message_id = original.get("message_id")
    if message_id:
        msg["In-Reply-To"] = message_id
        msg["References"] = message_id
    msg["Date"] = formatdate(localtime=True)

    reply_text = (text or "").strip()
    body = reply_text + "\n\n" + _quote_original(original)
    msg.set_content(body)
    return msg


def build_new_message(subject, body, to_list, cc_list=None, bcc_list=None, from_addr=""):
    """Собирает новое письмо (без отправки).

    to_list — основной получатель (To); cc_list/bcc_list — копия (Cc/Bcc).
    """
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = ", ".join(to_list) if to_list else ""
    if cc_list:
        msg["Cc"] = ", ".join(cc_list)
    if bcc_list:
        msg["Bcc"] = ", ".join(bcc_list)
    msg["Date"] = formatdate(localtime=True)
    msg.set_content(body or "")
    return msg


def send_message(msg: EmailMessage, config: dict) -> None:
    """Отправляет готовое письмо по SMTP. Бросает исключение при ошибке."""
    if not config.get("host"):
        raise ValueError("SMTP_HOST не задан")
    if config.get("use_ssl"):
        with smtplib.SMTP_SSL(config["host"], config["port"], timeout=30) as smtp:
            smtp.login(config["user"], config["password"])
            smtp.send_message(msg)
        return
    with smtplib.SMTP(config["host"], config["port"], timeout=30) as smtp:
        smtp.ehlo()
        smtp.starttls()
        smtp.ehlo()
        smtp.login(config["user"], config["password"])
        smtp.send_message(msg)


def send_reply(original: dict, text: str, config: dict | None = None) -> EmailMessage:
    """Собирает и отправляет письмо-ответ. Возвращает отправленное письмо.

    config — результат get_smtp_config(); если не передан, берётся из окружения.
    """
    cfg = config if config is not None else get_smtp_config()
    if cfg is None:
        raise RuntimeError("SMTP не настроен (SMTP_HOST/SMTP_USER/SMTP_PASSWORD)")
    msg = build_reply_message(original, text, cfg["from_addr"])
    send_message(msg, cfg)
    return msg
