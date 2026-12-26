"""web_tools — веб-поиск для чат-агента (Bing и Яндекс через браузер)."""

from web_tools.search import (
    CaptchaError,
    SearchError,
    SearchResult,
    bing_search,
    format_results,
    yandex_search,
)
from web_tools.tools import WEB_TOOLS, browser_web_search, web_search

__all__ = [
    "CaptchaError",
    "SearchError",
    "SearchResult",
    "bing_search",
    "yandex_search",
    "format_results",
    "WEB_TOOLS",
    "web_search",
    "browser_web_search",
]
