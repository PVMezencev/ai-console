"""Инструменты для чат-агента (сбор новостей и их LLM-обработка)."""

from __future__ import annotations

from datetime import datetime

from langchain_core.tools import tool

from news_tools.aggregator import get_items
from news_tools.sources import ALL_TOPICS, TOPICS, parse_topic
from news_tools.summarize import analyze_news, format_report, summarize_overview


@tool
def get_news_summary(topic: str = "all", max_items: int = 8) -> str:
    """Сводка последних новостей с проверкой на фейковость.

    Используй, когда пользователь спрашивает: «что нового?», «какие новости?»,
    «что происходит в IT/политике/экономике», «дай сводку новостей».
    Возвращает LLM-обработанную сводку: заголовки, краткое содержание,
    источники, даты и метки правдоподобности. Новости, похожие на фейк,
    помечены явно («похоже на фейк»).

    Параметр topic: "ит" / "хайтек" / "it", "политика" / "politics",
    "экономика" / "economy" или "all" (все темы).
    """
    return _news(topic, max_items)


NEWS_TOOLS = [get_news_summary]


def _news(topic: str, max_items: int) -> str:
    topic = (topic or "all").strip() or "all"
    try:
        parsed = parse_topic(topic)
    except ValueError as exc:
        return f"Не удалось понять тему «{topic}». {exc}"

    max_items = max(1, min(int(max_items or 8), 30))

    if parsed == "all":
        topics = ALL_TOPICS
    else:
        topics = [parsed]

    reports = []
    for key in topics:
        spec = TOPICS[key]
        items, errors = get_items([key], max_per_feed=max_items)
        items = items[:max_items]
        if not items:
            continue

        analyses = analyze_news(items, spec["label"])
        # Если LLM не дал разбор — пометим статус честно, без подмены
        status_note = ""
        if analyses is None:
            status_note = "⚠️ LLM не ответил, статусы не проверены"
            analyses = {}

        overview = summarize_overview(spec["label"], items, analyses) if analyses else ""

        report = format_report(
            spec["label"],
            items,
            analyses,
            overview,
            errors,
            compact=(parsed == "all"),
        )
        if status_note:
            report = status_note + "\n" + report
        reports.append(report)

    if not reports:
        return "Не удалось собрать новости ни по одной теме: ни один источник не отдал статей."

    if len(reports) == 1:
        return reports[0]

    generated_at = datetime.now().astimezone().strftime("%d.%m.%Y %H:%M")
    return "📰 Сводка новостей (все темы) — " + generated_at + "\n\n" + "\n\n".join(reports)
