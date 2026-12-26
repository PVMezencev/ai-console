"""Ядро веб-поиска: Bing (HTTP) и Яндекс через браузер (Playwright/Firefox).

Оба поисковика возвращают список ``SearchResult`` (title, url, snippet, path).
HTTP-поиск быстрый и не требует браузера; браузерный поиск устойчивее к
бот-защитам и даёт результаты Яндекса (основной русский ресурс).
"""

from __future__ import annotations

import base64
import glob
import html
import os
import re
from dataclasses import dataclass
from urllib.parse import parse_qs, quote, unquote, urlparse

import httpx

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64; rv:122.0) "
    "Gecko/20100101 Firefox/122.0"
)


@dataclass
class SearchResult:
    title: str
    url: str
    path: str = ""
    snippet: str = ""


class SearchError(RuntimeError):
    """Ошибка веб-поиска."""


class CaptchaError(SearchError):
    """Поисковик вернул защиту от ботов (SmartCaptcha)."""


def _strip_tags(markup: str) -> str:
    text = re.sub(r"<[^>]+>", "", markup)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _unwrap_bing_href(href: str) -> str:
    """Разворачивает обёрточную ссылку Bing (ck/a?...&u=...) в реальную URL."""
    try:
        href = html.unescape(href)
        params = parse_qs(urlparse(href).query)
        u = (params.get("u") or [""])[0]
        # u=a1<base64(url)> — первый символ 'a1' — метка версии; остальное — base64
        if len(u) > 2 and u.startswith("a1"):
            try:
                return base64.b64decode(u[2:] + "==").decode("utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                pass
        return href
    except Exception:  # noqa: BLE001
        return href


# --------------------------------------------------------------------------- #
# Bing (HTTP, без браузера)
# --------------------------------------------------------------------------- #


def _bing_search(query: str, max_results: int) -> list[SearchResult]:
    """Поиск через Bing (HTML, без браузера)."""
    try:
        response = httpx.get(
            "https://www.bing.com/search",
            params={"q": query, "mkt": "ru-RU", "setlang": "ru-RU"},
            headers={
                "User-Agent": USER_AGENT,
                "Accept-Language": "ru-RU,ru;q=0.9",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
            timeout=30.0,
            follow_redirects=True,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise SearchError(f"Bing недоступен: {exc}") from exc

    html_page = response.text
    blocks = re.findall(r'<li class="b_algo"[^>]*>(.*?)</li>', html_page, re.S)
    results: list[SearchResult] = []
    for block in blocks:
        h2 = re.search(r'<h2>\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not h2:
            continue
        href, title_html = h2.groups()
        title = _strip_tags(title_html)
        url = _unwrap_bing_href(href)
        if url.startswith("/ck/a") or not url:
            continue
        snip_match = re.search(r'<p[^>]*class="b_lineclamp[^"]*"[^>]*>(.*?)</p>', block, re.S)
        if not snip_match:
            snip_match = re.search(r'<p[^>]*>(.*?)</p>', block, re.S)
        snippet = _strip_tags(snip_match.group(1)) if snip_match else ""
        results.append(SearchResult(title=title, url=url, path="", snippet=snippet))
        if len(results) >= max_results:
            break
    return results


# --------------------------------------------------------------------------- #
# Яндекс через браузер (Playwright, Firefox)
# --------------------------------------------------------------------------- #

_FIREFOX_FALLBACK_GLOB = "~/.cache/ms-playwright/firefox-*/firefox/firefox"


def _find_firefox_executable() -> str | None:
    explicit = os.getenv("PLAYWRIGHT_FIREFOX_PATH")
    if explicit and os.path.isfile(explicit):
        return explicit
    candidates = sorted(glob.glob(os.path.expanduser(_FIREFOX_FALLBACK_GLOB)))
    return candidates[-1] if candidates else None


def _launch_firefox(p):
    try:
        return p.firefox.launch(headless=True)
    except Exception:  # noqa: BLE001 — бинарь не найден в registry
        pass
    executable = _find_firefox_executable()
    if not executable:
        raise SearchError(
            "Не удалось запустить Firefox в Playwright: нет установленного бинаря. "
            "Установите: uv run playwright install firefox "
            "(или задайте PLAYWRIGHT_FIREFOX_PATH)."
        )
    return p.firefox.launch(headless=True, executable_path=executable)


_RESULTS_JS = """(max) => {
    const items = [];
    for (const a of Array.from(document.querySelectorAll('a[href]'))) {
        if (!/OrganicTitle-Link link/.test(String(a.className))) continue;
        const card = a.closest('[class*=serp-item], [data-serp-item]') ||
                     a.closest('div[class*=Organic]');
        const pathEl = card ? card.querySelector('.Path-Item, a[class*=Path]') : null;
        const snipEl = card ? card.querySelector('.OrganicTextContentSpan, .Organic-Subtitle') : null;
        items.push({
            title: (a.innerText || '').trim(),
            url: a.href || '',
            path: (pathEl?.innerText || '').trim(),
            snippet: (snipEl?.innerText || '').trim(),
        });
        if (items.length >= max) break;
    }
    return items;
}"""


def _extract_results(page, max_results: int):
    # evaluate может упасть на ре-навигации; делаем одно безопасное повторение
    last_exc = None
    for _ in range(2):
        try:
            return page.evaluate(_RESULTS_JS, max_results)
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            try:
                page.wait_for_timeout(1500)
            except Exception:  # noqa: BLE001
                pass
    raise SearchError(f"Страница результатов не прочитана: {last_exc}")


def _yandex_search(query: str, max_results: int) -> list[SearchResult]:
    """Поиск через Яндекс в браузере (Firefox, Playwright)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # noqa: BLE001
        raise SearchError(
            "Playwright не установлен. Установите: uv sync --extra login && "
            "uv run playwright install firefox"
        ) from exc

    try:
        with sync_playwright() as p:
            browser = _launch_firefox(p)
            try:
                context = browser.new_context(locale="ru-RU", timezone_id="Europe/Moscow")
                page = context.new_page()

                # Прогрев cookies — без этого Яндекс отдаёт SmartCaptcha
                page.goto("https://yandex.ru/", wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(2000)

                page.goto(
                    "https://yandex.ru/search/?text=" + quote(query, safe=""),
                    wait_until="domcontentloaded",
                    timeout=30000,
                )
                page.wait_for_timeout(3000)

                # Капча: проверяем по URL и по тексту (с допусками на ре-навигации)
                captcha_url = "showcaptcha" in (page.url or "")
                try:
                    captcha_text = page.evaluate(
                        "() => /вы не робот|smartcaptcha/i.test(document.body?.innerText ?? '')"
                    )
                except Exception:  # noqa: BLE001 — evaluate мог упасть на ре-навигации
                    captcha_url = True
                    captcha_text = True
                if captcha_url or captcha_text:
                    raise CaptchaError(
                        "Яндекс вернул защиту от ботов (SmartCaptcha). "
                        "Повторите попытку позже — капча временная."
                    )

                raw = _extract_results(page, max_results)
            finally:
                browser.close()
    except (CaptchaError, SearchError):
        raise
    except Exception as exc:  # noqa: BLE001
        raise SearchError(f"Не удалось выполнить поиск в Яндексе: {exc}") from exc

    results: list[SearchResult] = []
    for item in raw or []:
        title = (item.get("title") or "").strip()
        url = (item.get("url") or "").strip()
        if not title and not url:
            continue
        results.append(
            SearchResult(
                title=title,
                url=url,
                path=(item.get("path") or "").strip(),
                snippet=(item.get("snippet") or "").strip(),
            )
        )
    return results


def bing_search(query: str, max_results: int = 5) -> list[SearchResult]:
    """Поиск через Bing (HTTP, без браузера)."""
    query = (query or "").strip()
    if not query:
        raise SearchError("Пустой поисковый запрос.")
    max_results = min(max(1, int(max_results)), 20)
    return _bing_search(query, max_results)


def yandex_search(query: str, max_results: int = 5) -> list[SearchResult]:
    """Поиск через Яндекс в браузере (Playwright/Firefox)."""
    query = (query or "").strip()
    if not query:
        raise SearchError("Пустой поисковый запрос.")
    max_results = min(max(1, int(max_results)), 10)
    return _yandex_search(query, max_results)


# --------------------------------------------------------------------------- #
# Форматирование вывода
# --------------------------------------------------------------------------- #


def format_results(results: list[SearchResult], query: str, source: str) -> str:
    if not results:
        return f"Поиск ({source}) по запросу «{query}»: ничего не найдено."
    lines = [f"Поиск ({source}) по запросу «{query}» — {len(results)} результатов:", ""]
    for i, r in enumerate(results, 1):
        lines.append(f"{i}. {r.title or '(без заголовка)'}")
        if r.url:
            lines.append(f"   {r.url}")
        if r.path:
            lines.append(f"   путь: {r.path}")
        if r.snippet:
            lines.append(f"   {r.snippet}")
    return "\n".join(lines)
