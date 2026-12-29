"""Ответы на письма: поиск цели, сборка ответа, отправка через SMTP.

Инструмент `reply_to_email` — для чат-агента. Чистый поиск/матчинг
вынесен в функции `search_inbox` и `find_target`, чтобы его можно было
тестировать без сети.
"""

from __future__ import annotations

import os
import re
from typing import Any

from langchain_core.tools import tool

from email_tools.send import get_smtp_config, send_reply

SEARCH_LIMIT = 30


def _imap_settings():
    return {
        "host": (os.getenv("IMAP_HOST") or "").strip(),
        "port": int((os.getenv("IMAP_PORT") or "993").strip() or "993"),
        "user": (os.getenv("IMAP_USER") or "").strip(),
        "password": (os.getenv("IMAP_PASSWORD") or ""),
    }


def is_configured() -> bool:
    """Настроен ли IMAP-доступ (без отправки писем)."""
    s = _imap_settings()
    return bool(s["host"] and s["user"] and s["password"])


def search_inbox(limit: int = SEARCH_LIMIT) -> list[dict]:
    """Последние N писем INBOX (новые сверху).

    Возвращает список dict'ов: uid, subject, sender, date, message_id, body.
    """
    from imap_tools import MailBox

    s = _imap_settings()
    if not (s["host"] and s["user"] and s["password"]):
        return []
    with MailBox(s["host"], s["port"]).login(s["user"], s["password"], initial_folder="INBOX") as mb:
        emails = []
        for m in mb.fetch("ALL", limit=limit, reverse=True, mark_seen=False):
            emails.append({
                "uid": m.uid,
                "subject": m.subject or "(без темы)",
                "sender": m.from_ or "(неизвестный отправитель)",
                "date": str(m.date),
                "message_id": m.obj["Message-ID"],
                "body": (m.text or m.html or "")[:3000],
            })
        return emails


def find_target(emails: list[dict], selector: str) -> dict[str, Any]:
    """Находит письмо по UID или по подстроке (тема/отправитель).

    Возвращает {"status": "ok"|"ambiguous"|"not_found", ...}.
    """
    selector = (selector or "").strip()
    if not selector:
        return {"status": "not_found", "matches": [], "error": "Пустой селектор"}

    digits_re = re.compile(r"^\d+$")
    if digits_re.match(selector):
        for e in emails:
            if str(e["uid"]) == selector:
                return {"status": "ok", "match": e}
        return {"status": "not_found", "matches": []}

    needle = selector.lower()
    matches = [e for e in emails
               if needle in (e["subject"] or "").lower() or needle in (e["sender"] or "").lower()]
    if not matches:
        return {"status": "not_found", "matches": []}
    if len(matches) == 1:
        return {"status": "ok", "match": matches[0]}
    return {"status": "ambiguous", "matches": matches}


def _format_matches(matches: list[dict], limit: int = 10) -> str:
    lines = []
    for e in matches[:limit]:
        lines.append(f"- UID {e['uid']} · {e['sender']} · {e['subject']}")
    return "\n".join(lines)


def _reply_email(selector, text):
    """Оркестрация: поиск → проверка → отправка. Текст возвращается в виде строки."""
    if not is_configured():
        return (
            "❌ IMAP не настроен (IMAP_HOST/IMAP_USER/IMAP_PASSWORD). "
            "Заполните их в .env, иначе инструмент не может найти письмо."
        )

    selector = (selector or "").strip()
    try:
        matches_source = search_inbox()
    except Exception as e:
        return f"❌ Ошибка подключения к почтовому ящику: {e}"

    result = find_target(matches_source, selector)

    if result["status"] == "not_found":
        return (
            f"❌ Письмо по селектору «{selector}» не найдено среди последних "
            f"{len(matches_source)} писем. Уточните UID, тему или отправителя."
        )
    if result["status"] == "ambiguous":
        return (
            "❌ Нашёл несколько писем — уточните, на какое ответить:\n"
            + _format_matches(result["matches"])
        )

    match = result["match"]

    text = (text or "").strip()
    if not text:
        return (
            f"⚠️ Какой текст ответа отправить? (Цель найдена: письмо от {match['sender']} — "
            f"«{match['subject']}»)\n"
            "Спросите пользователя и передайте текст в параметр text."
        )

    if get_smtp_config() is None:
        return (
            "❌ SMTP не настроен. Задайте в .env: SMTP_HOST, SMTP_USER, SMTP_PASSWORD "
            "(SMTP_PORT по умолчанию 587, SMTP_FROM — адрес отправителя; "
            "SMTP_USE_SSL=true для серверов с прямым SSL)."
        )

    try:
        send_reply(match, text)
    except Exception as e:
        return f"❌ Не удалось отправить ответ: {e}"

    return (
        f"✅ Ответ отправлен: письмо от {match['sender']} — «{match['subject']}»\n"
        f"   Тема: Re: {match['subject']}"
    )


@tool
def reply_to_email(email_selector: str, text: str | None = None) -> str:
    """Отправить ответ на одно из писем в почтовом ящике.

    Используй, когда пользователь просит:
    - ответить на письмо / отправить ответ в email;
    - написать в ответ на конкретное письмо.

    Параметры:
    - email_selector (строка) — UID письма, фрагмент темы или отправителя
      (например, «1234» или «Иван»);
    - text (строка, необязательно) — текст ответа. Если не уверен, что текст
      известен сразу, НЕ ВЫЗЫВАЙ этот инструмент — сначала спроси пользователя,
      какой текст отправить; инструмент сам попросит уточнение, если текст
      не задан.

    Инструмент НИКОГДА не отправляет ответ без явно заданного текста:
    вернёт запрос уточнения, если текст не указан, и вопрос, какое письмо
    отвечать, если совпадений несколько.
    """
    return _reply_email(email_selector, text)


REPLY_TOOLS = [reply_to_email]
