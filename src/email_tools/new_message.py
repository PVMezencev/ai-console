"""Отправка новых писем: парсинг получателей, тема (явная или из текста), SMTP.

Инструмент `send_email` — для чат-агента.
"""

from __future__ import annotations

import re
from typing import Optional

from langchain_core.tools import tool

from email_tools.send import build_new_message, get_smtp_config, send_message

RE_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
RE_SEPARATORS = re.compile(r"[;,]")
MAX_SUBJECT_LEN = 120


def parse_recipients(raw):
    """Разбирает строку получателей (по «,» / «;»).

    Возвращает (valid, invalid): valid — список уникальных адресов в порядке
    появления, invalid — невалидные (сохранены для честной ошибки).
    """
    raw = (raw or "").strip()
    if not raw:
        return [], []
    seen = set()
    valid, invalid = [], []
    for item in RE_SEPARATORS.split(raw):
        email = item.strip().lower()
        if not email:
            continue
        if not RE_EMAIL.match(email):
            invalid.append(email)
            continue
        if email in seen:
            continue
        seen.add(email)
        valid.append(email)
    return valid, invalid


def _heuristic_subject(body: str) -> str:
    for line in (body or "").splitlines():
        line = line.strip()
        if line:
            return re.sub(r"\s+", " ", line)[:80].strip()
    return "Новое сообщение"


def ensure_subject(body: str, subject: Optional[str]) -> tuple[str, str]:
    """Возвращает (subject, how): how — «explicit» / «llm» / «heuristic»."""
    if subject and subject.strip():
        text = subject.strip()
        return text[:MAX_SUBJECT_LEN], "explicit"

    try:
        from ai_console.llm import get_llm
        llm = get_llm()
        prompt = (
            "Сформулируй короткую тему письма на русском (до 70 символов, без кавычек, "
            "без знака препинания в конце, без префикса «Тема:») на основе текста письма. "
            "Верни ТОЛЬКО тему, без пояснений и без кавычек.\n\nТекст письма:\n"
            + (body or "")[:2000]
        )
        content = (llm.invoke(prompt).content or "").strip()
        content = content.split("\n")[0].strip()
        content = re.sub(r'^["«»“”]+|["«»“”]+$', "", content).strip()
        content = re.sub(r"^(Тема|Subject)\s*:?\s*", "", content, flags=re.IGNORECASE).strip()
        if content and 3 <= len(content) <= MAX_SUBJECT_LEN:
            return content, "llm"
    except Exception:
        pass
    return _heuristic_subject(body or ""), "heuristic"


def _smtp_not_configured() -> str:
    return (
        "❌ SMTP не настроен. Задайте в .env: SMTP_HOST, SMTP_USER, SMTP_PASSWORD "
        "(SMTP_PORT по умолчанию 587, SMTP_FROM — адрес отправителя; "
        "SMTP_USE_SSL=true для серверов с прямым SSL)."
    )


def send_new_email(recipients, body, subject=None, bcc=False) -> str:
    """Оркестрация: разбор → проверка → сборка → отправка. Текст как строка."""
    raw = (recipients or "").strip()
    if not raw:
        return "⚠️ Укажите получателей письма. Спросите пользователя и передайте их в параметр recipients."

    body = (body or "").strip()
    if not body:
        return "⚠️ Укажите текст письма (body). Спросите пользователя и передайте его в параметр body."

    valid, invalid = parse_recipients(raw)
    if not valid:
        return (
            "❌ Адрес получателя не распознан из «" + raw + "». "
            "Проверьте формат адресов (например, «ivan@example.com, anna@example.com»)."
        )
    if invalid:
        return (
            "❌ Некорректные адреса получателей: " + ", ".join(invalid) + ". "
            "Укажите корректные адреса и повторите — письмо не отправлено."
        )

    cfg = get_smtp_config()
    if cfg is None:
        return _smtp_not_configured()

    subject_text, how = ensure_subject(body, subject)

    to = [valid[0]]
    rest = valid[1:]
    cc_list = [] if bcc else rest
    bcc_list = rest if bcc else []
    msg = build_new_message(subject_text, body, to, cc_list, bcc_list, cfg["from_addr"])

    try:
        send_message(msg, cfg)
    except Exception as e:
        return f"❌ Не удалось отправить письмо: {e}"

    how_note = {
        "explicit": "явно задана",
        "llm": "сформулирована по тексту",
        "heuristic": "сформулирована эвристически по первой строке текста",
    }.get(how, "сформулирована по тексту")
    lines = [f"✅ Письмо отправлено."]
    lines.append(f"   Тема: «{subject_text}» ({how_note})")
    lines.append(f"   Кому: {valid[0]}")
    if cc_list:
        lines.append(f"   Копия: {', '.join(cc_list)}")
    if bcc_list:
        lines.append(f"   Скрытая копия: {', '.join(bcc_list)}")
    return "\n".join(lines)


@tool
def send_email(recipients: str = "", body: str = "", subject: Optional[str] = None,
               bcc: bool = False) -> str:
    """Отправить новое письмо по SMTP.

    Используй, когда пользователь просит:
    - отправить/написать новое письмо, сообщение кому-либо;
    - отправить письмо нескольким получателям.

    Параметры:
    - recipients (строка) — адреса получателей через запятую
      (например, «ivan@example.com, anna@example.com»). Если не указан —
      инструмент вернёт уточнение (сначала спроси пользователя).
    - body (строка) — текст письма. Если не указан — инструмент вернёт уточнение.
    - subject (строка, опционально) — тема письма. Если НЕ указана — будет
      сформулирована по тексту письма (через модель; при недоступности —
      первой строкой текста и честной пометкой «сформулирована эвристически»).
    - bcc (bool, по умолчанию false) — если true, все получатели, кроме первого,
      отправляются СКРЫТОЙ копией (Bcc). По умолчанию все получатели, кроме
      первого, отправляются КОПИЕЙ (Cc, не скрытой).

    Инструмент НЕ отправляет письмо без адресов и текста — возвращает уточнение.
    Если передан хотя бы один некорректный адрес — письмо НЕ отправляется.
    """
    return send_new_email(recipients, body, subject, bcc)


NEW_EMAIL_TOOLS = [send_email]
