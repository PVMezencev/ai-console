"""news_tools — сводка новостей с проверкой на фейковость."""

from news_tools.aggregator import NewsItem, get_items, fetch_feed
from news_tools.sources import TOPICS, ALL_TOPICS, parse_topic
from news_tools.summarize import (
    analyze_news,
    format_report,
    summarize_overview,
)
from news_tools.tools import NEWS_TOOLS, get_news_summary

__all__ = [
    "NewsItem",
    "get_items",
    "fetch_feed",
    "TOPICS",
    "ALL_TOPICS",
    "parse_topic",
    "analyze_news",
    "format_report",
    "summarize_overview",
    "NEWS_TOOLS",
    "get_news_summary",
]
