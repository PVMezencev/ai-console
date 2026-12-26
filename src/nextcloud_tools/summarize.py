"""Суммаризация сообщений чата через LLM.

Парсит период («час», «сутки», «неделя», «2 часа», «48h», «7d»), форматирует
сообщения и просит LLM составить один сводный отчёт.
"""

from __future__ import annotations

import re
from datetime import datetime

from ai_console.llm import get_llm

_UNITS = {
    "час": 3600, "часа": 3600, "часов": 3600, "часу": 3600, "hour": 3600, "hours": 3600, "h": 3600, "hr": 3600,
    "минута": 60, "минуты": 60, "минут": 60, "minute": 60, "minutes": 60, "min": 60,
    "сутки": 86400, "суток": 86400, "сут": 86400,
    "день": 86400, "дня": 86400, "дней": 86400, "day": 86400, "days": 86400, "d": 86400,
    "неделя": 604800, "недели": 604800, "недель": 604800, "week": 604800, "weeks": 604800, "w": 604800,
    "месяц": 2592000, "месяца": 2592000, "месяцев": 2592000, "month": 2592000, "months": 2592000,
}


class PeriodParseError(ValueError):
    """Период не удалось понять."""


def parse_period(text: str) -> int:
    """Парсит период в секундах.

    Поддерживает: «1 час», «2 часа», «сутки», «3 дня», «неделя», «2 недели»,
    «месяц», «24h», «48h», «1d», «1w», «7d». Без числа — 1 единица.

    Возвращает число секунд. Непонятное значение — PeriodParseError.
    """
    if text is None:
        raise PeriodParseError("Период не указан.")
    t = text.strip().lower().rstrip(".")
    if not t:
        raise PeriodParseError("Период не указан.")
    m = re.match(r"^\s*(\d+)?\s*([a-zа-яё]+)(?:\b|\s|$)", t)
    if not m:
        raise PeriodParseError(
            f"Не удалось понять период «{text}». Примеры: «1 час», «сутки», «3 дня», "
            "«неделя», «2 недели», «24h», «7d»."
        )
    number = int(m.group(1)) if m.group(1) else 1
    unit = m.group(2)
    seconds_per = _UNITS.get(unit)
    if not seconds_per:
        raise PeriodParseError(
            f"Не удалось понять период «{text}». Примеры: «1 час», «сутки», «3 дня», "
            "«неделя», «2 недели», «24h», «7d»."
        )
    seconds = number * seconds_per
    if seconds <= 0:
        raise PeriodParseError("Период должен быть положительным.")
    return seconds


def plural(n: int, one: str, few: str, many: str) -> str:
    n = abs(n) % 100
    d = n % 10
    if 11 <= n <= 19:
        return many
    if d == 1:
        return one
    if 2 <= d <= 4:
        return few
    return many


def period_description(seconds: int) -> str:
    """Человеко-читаемое описание периода («за сутки», «за 2 часа»)."""
    if seconds < 3600:
        n = max(1, seconds // 60)
        return f"за {n} {plural(n, 'минуту', 'минуты', 'минут')}"
    if seconds < 86400:
        n = max(1, round(seconds / 3600))
        return f"за {n} {plural(n, 'час', 'часа', 'часов')}"
    days = round(seconds / 86400)
    if days < 14:
        if days == 1:
            return "за сутки"
        return f"за {days} {plural(days, 'день', 'дня', 'дней')}"
    if days < 30:
        n = max(1, round(days / 7))
        return f"за {n} {plural(n, 'неделю', 'недели', 'недель')}"
    n = max(1, round(days / 30))
    return f"за {n} {plural(n, 'месяц', 'месяца', 'месяцев')}"


def _format_for_prompt(messages: list[dict]) -> str:
    lines = []
    for m in messages:
        ts = m.get("datetime") or ""
        if m.get("system_message"):
            lines.append(f"[{ts}] (система) {m['system_message']}")
            continue
        author = m.get("actor_display_name") or m.get("actor_id") or "?"
        text = m.get("message") or ""
        lines.append(f"[{ts}] {author}: {text}")
    return "\n".join(lines)


def _trim_history(messages: list[dict], limit: int = 500) -> list[dict]:
    if len(messages) <= limit:
        return messages
    return messages[-limit:]


def summarize_messages(messages: list[dict], period_text: str, room_title: str) -> str:
    """Сводит сообщения в один отчёт через LLM. При сбое — сырые сообщения."""
    if not messages:
        return "В чате за указанный период сообщений нет."
    blob = _format_for_prompt(_trim_history(messages))
    prompt = (
        f"Ты — ассистент, составляющий сводный отчёт по чату Nextcloud Talk.\n"
        f"Чат: «{room_title}»\n"
        f"Период: {period_text}\n\n"
        "Прочитай сообщения за период и составь краткий сводный отчёт на русском языке:\n"
        "- какие темы/события/объявления обсуждались и что важно произошло;\n"
        "- о чём спрашивали / какие вопросы остались открыты;\n"
        "- что требует внимания или решения.\n"
        "Не выдумывай факты. Не добавляй ничего, чего нет в сообщениях.\n"
        "Формат: 3–8 коротких пунктов, без заголовков и markdown.\n\n"
        f"Сообщения:\n{blob}"
    )
    try:
        llm = get_llm()
        resp = llm.invoke(prompt)
        text = resp.content.strip()
        if text:
            return f"Сводка: {period_text}, чат «{room_title}» ({len(messages)} сообщ.)\n\n{text}"
        raise RuntimeError("пустой ответ LLM")
    except Exception as exc:
        # LLM недоступна — возвращаем сырые данные, но не роняем инструмент
        lines = [f"Сводка (LLM недоступна, сырые данные): {period_text}, чат «{room_title}»"]
        lines.append(f"Сообщений: {len(messages)}")
        for m in messages[-40:]:
            ts = m.get("datetime") or ""
            if m.get("system_message"):
                lines.append(f"  [{ts}] (система) {m['system_message']}")
                continue
            author = m.get("actor_display_name") or m.get("actor_id") or "?"
            text = (m.get("message") or "").strip()
            if len(text) > 300:
                text = text[:300] + "…"
            lines.append(f"  [{ts}] {author}: {text}")
        lines.append(f"Предупреждение: не удалось суммаризировать через LLM ({exc}).")
        return "\n".join(lines)


def polish_message(text: str) -> str:
    """Переформулирует сообщение через LLM (сохраняет факты)."""
    prompt = (
        "Переформулируй следующее сообщение для отправки в корпоративный чат.\n"
        "Сохраняй все факты и смысл. Сделай текст ясным и читаемым, но не выдумывай ничего, "
        "чего нет в исходнике. Верни ТОЛЬКО готовый текст сообщения, без комментариев и заголовков.\n\n"
        f"Исходное сообщение:\n{text}"
    )
    llm = get_llm()
    resp = llm.invoke(prompt)
    out = resp.content.strip()
    # убрать возможную обводку кавычками
    if len(out) >= 2 and out[0] in "\"'«" and out[-1] in "\"'»":
        out = out[1:-1].strip()
    return out
