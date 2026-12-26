"""Ядро сводки новостей: LLM-анализ каждого материала + сборка отчёта."""

from __future__ import annotations

import json
import re
from datetime import datetime

from news_tools.aggregator import NewsItem

VALID_VERDICTS = {"норма", "подозрительно", "фейк"}

_VERDICT_LABEL = {
    "норма": "✅ Надёжно",
    "подозрительно": "⚠️ Подозрительно",
    "фейк": "🚫 Похоже на фейк",
}


def _clean(text: str, limit: int = 600) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()[:limit]


def _first_json_array(text: str) -> list | None:
    """Выдирает первый валидный JSON-массив из ответа модели."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)

    start = text.find("[")
    if start == -1:
        # модель иногда возвращает объект-обёртку: {"items": [...]}
        start = text.find("{")
        if start == -1:
            return None
        try:
            obj = json.loads(text[start:])
            if isinstance(obj, dict):
                for v in obj.values():
                    if isinstance(v, list):
                        return v
        except json.JSONDecodeError:
            pass
        return None

    depth = 0
    for i in range(start, len(text)):
        c = text[i]
        if c == "[":
            depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0:
                try:
                    arr = json.loads(text[start:i + 1])
                    if isinstance(arr, list):
                        return arr
                except json.JSONDecodeError:
                    pass
                return None
    return None


class NewsAnalysisError(RuntimeError):
    """Ошибка LLM-анализа новостей."""


def _build_analysis_prompt(items: list[NewsItem], topic_label: str) -> str:
    lines = [
        "Ты — редактор и фактолог финансовой/IT/политической повестки. "
        "Тебе дают список новостей (заголовок, источник, дата, сниппет). "
        "Для каждой новости проверь наличие признаков фейка и прокомментируй саму новость.",
        "",
        "Верни ТОЛЬКО валидный JSON-массив объектов (без текста, без маркдауна):",
        '[{"index": <число>, "verdict": "норма"|"подозрительно"|"фейк", '
        '"reason": "<одна короткая причина>", "summary": "<1-2 предложения по сути>"}]',
        "",
        "Критерии оценки «фейк» (что именно чаще всего уводит в неправду):",
        "- непроверяемый источник без узнаваемой маркировки (анонимный сайт/паблик без единой проверяемой точки)",
        "- кликбейтный заголовок («ШОК», «Секрет», «Последнее», «Не верьте», «Гигантский») без конкретики",
        "- заголовок обещает сенсацию, а сниппет фактически пустой или повторяет заголовок",
        "- обещан конкретный факт без источника: нетиматический источник, не подтверждаемая цифра, нет даты автора",
        "- эмоциональный лид-ин без фактов и имён",
        "",
        "Для нормальных сайтов (Коммерсант, Хабр, VC.ru) большинство новостей — нормальные.",
        "Если не уверены — verdict «подозрительно», не «фейк».",
        "",
        f"Тема: {topic_label}",
        "Новости:",
    ]
    for i, item in enumerate(items, 1):
        date = item.pub_date.strftime("%Y-%m-%d %H:%M") if item.pub_date else "дата неизвестна"
        lines.append(
            f"{i}. [{item.source}, {date}] {item.title} — {item.snippet[:350]}"
        )
    return "\n".join(lines)


def _normalize_analysis(raw: list, max_items: int) -> dict[int, dict]:
    """Превращает сырые элементы ответа в словарь index → {verdict, reason, summary}."""
    out: dict[int, dict] = {}
    for el in raw:
        try:
            idx = int(el.get("index"))
            verdict = str(el.get("verdict", "норма")).strip().lower()
            if verdict not in VALID_VERDICTS:
                verdict = "норма"
            out[idx] = {
                "verdict": verdict,
                "reason": _clean(str(el.get("reason", "")), 300),
                "summary": _clean(str(el.get("summary", "")), 500),
            }
        except (ValueError, TypeError, AttributeError):
            continue
    return out


def analyze_news(items: list[NewsItem], topic_label: str) -> dict[int, dict] | None:
    """Один LLM-вызов для всех новостей темы. Возвращает {index: {...}} или None при сбое."""
    if not items:
        return {}
    try:
        from ai_console.llm import get_llm
        prompt = _build_analysis_prompt(items, topic_label)
        response = get_llm().invoke(prompt)
        text = response.content if isinstance(response.content, str) else str(response.content)
        parsed = _first_json_array(text)
        if parsed is None:
            return None
        return _normalize_analysis(parsed, len(items))
    except Exception:  # noqa: BLE001
        return None


def _overview_prompt(topic_label: str, items: list[NewsItem], analyses: dict[int, dict]) -> str:
    lines = [
        f"Составь короткую сводку по теме «{topic_label}» за последний день: 3-5 предложений, "
        "главные темы и что важно знать читателю. Без HTML, без списков, без маркдауна. "
        "Упомяни заголовки источников. Никаких обещаний «вскоре будет» и лишней мудрости.",
        "",
        "Новости:",
    ]
    for i, item in enumerate(items, 1):
        a = analyses.get(i)
        status = {"норма": "норма", "подозрительно": "подозрительно", "фейк": "похоже на фейк"}.get(
            (a or {}).get("verdict", "норма"), "норма"
        )
        lines.append(f"- {item.title} ({item.source}, статус: {status})")
    return "\n".join(lines)


def summarize_overview(topic_label: str, items: list[NewsItem], analyses: dict[int, dict]) -> str:
    """Сводка-абзац по теме (LLM). При сбое возвращает пустую строку."""
    if not items:
        return ""
    try:
        from ai_console.llm import get_llm
        text = get_llm().invoke(_overview_prompt(topic_label, items, analyses)).content
        text = text if isinstance(text, str) else str(text)
        return _clean(text, 1500)
    except Exception:  # noqa: BLE001
        return ""


def _format_date(item: NewsItem) -> str:
    if item.pub_date is None:
        return "дата неизвестна"
    return item.pub_date.strftime("%d.%m.%Y %H:%M")


def format_report(topic_label: str, items: list[NewsItem], analyses: dict[int, dict] | None,
                  overview: str, errors: list[str] | None = None,
                  generated_at: datetime | None = None,
                  compact: bool = False) -> str:
    """Собирает итоговый текст сводки.

    compact=True — без большого заголовка (для режима «все темы»).
    """
    analyses = analyses or {}
    generated_at = generated_at or datetime.now().astimezone()
    sources = sorted({i.source for i in items})

    if compact:
        lines = [
            f"━━ {topic_label} ━━",
            f"Источники: {', '.join(sources)}",
            f"Собрано: {generated_at.strftime('%d.%m.%Y %H:%M')} · статей: {len(items)}",
            "",
        ]
    else:
        lines = [
            f"📰 Сводка новостей: {topic_label}",
            f"Источники: {', '.join(sources)}",
            f"Собрано: {generated_at.strftime('%d.%m.%Y %H:%M')} · статей: {len(items)}",
            "",
        ]
    if overview:
        lines += [overview, ""]
    lines += ["Детализация:", ""]

    for i, item in enumerate(items, 1):
        a = analyses.get(i) or {}
        verdict = a.get("verdict", "норма")
        banner = _VERDICT_LABEL.get(verdict, "✅ Надёжно")
        lines.append(f"{i}. {item.title}")
        lines.append(f"   {item.source} · {_format_date(item)} · {banner}")
        if a.get("summary"):
            lines.append(f"   {a['summary']}")
        elif item.snippet:
            lines.append(f"   {item.snippet[:250]}")
        if verdict in ("подозрительно", "фейк") and a.get("reason"):
            lines.append(f"   ⚠️ Причина: {a['reason']}")
        if item.link:
            lines.append(f"   {item.link}")
        lines.append("")

    if errors:
        lines.append("⚠️ Не удалось загрузить: " + "; ".join(errors))
        lines.append("")

    lines.append(
        "Примечание: оценка «фейк» / «подозрительно» — эвристика LLM по признакам "
        "материала, а не подтверждение/опровержение истинности. Проверяйтесь перед цитированием."
    )
    return "\n".join(lines)
