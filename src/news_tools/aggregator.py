"""Сбор новостей: парсинг RSS-лент → список статей."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx

from news_tools.sources import TOPICS

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64; rv:122.0) "
    "Gecko/20100101 Firefox/122.0"
)


class NewsFetchError(RuntimeError):
    """Ошибка загрузки RSS-ленты."""


class NewsItem:
    def __init__(self, topic: str, topic_label: str, source: str, source_url: str,
                 title: str, link: str, pub_date: datetime | None, snippet: str):
        self.topic = topic
        self.topic_label = topic_label
        self.source = source
        self.source_url = source_url
        self.title = title
        self.link = link
        self.pub_date = pub_date
        self.snippet = snippet

    def __repr__(self) -> str:  # pragma: no cover
        return f"NewsItem({self.title!r})"


def _strip(markup: str) -> str:
    text = re.sub(r"<[^>]+>", " ", markup or "")
    text = text.replace("&quot;", '"').replace("&#39;", "'").replace("&amp;", "&")
    return re.sub(r"\s+", " ", text).strip()


def _parse_pub_date(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        return parsedate_to_datetime(text.strip())
    except Exception:  # noqa: BLE001
        return None


def _sort_key(item: "NewsItem"):
    """Ключ для сортировки: новее — первыми. Нет даты — в конец."""
    if item.pub_date is None:
        return (0, datetime.min.replace(tzinfo=timezone.utc))
    d = item.pub_date
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return (1, d)


def _iter_items(feed_xml: str):
    try:
        root = ET.fromstring(feed_xml)
    except ET.ParseError as exc:
        raise NewsFetchError(f"Не удалось разобрать RSS: {exc}") from exc
    for item in root.findall(".//item"):
        yield item


def fetch_feed(url: str, source: str, topic: str, timeout: float = 30.0,
               max_items: int = 12) -> tuple[list[NewsItem], str | None]:
    """Загружает RSS-ленту. Возвращает (items, error_message_or_none)."""
    try:
        response = httpx.get(
            url,
            headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml,application/xml,text/xml,*/*"},
            timeout=timeout,
            follow_redirects=True,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        return [], f"{source}: {exc}"

    topic_spec = TOPICS[topic]
    items: list[NewsItem] = []
    try:
        for item in _iter_items(response.text):
            title_el = item.find("title")
            link_el = item.find("link")
            date_el = item.find("pubDate")
            desc_el = item.find("description")
            title = _strip(title_el.text if title_el is not None else "")
            link = (link_el.text or "").strip() if link_el is not None else ""
            pub_date = _parse_pub_date(date_el.text if date_el is not None else None)
            snippet = _strip((desc_el.text or "") if desc_el is not None else "")
            if snippet:
                snippet = snippet[:600]
            if not title:
                title = snippet[:80] if snippet else "(без заголовка)"
            items.append(
                NewsItem(
                    topic=topic,
                    topic_label=topic_spec["label"],
                    source=source,
                    source_url=url,
                    title=title,
                    link=link,
                    pub_date=pub_date,
                    snippet=snippet,
                )
            )
            if len(items) >= max_items:
                break
    except NewsFetchError as exc:
        return [], f"{source}: {exc}"
    return items, None


def get_items(topic_keys: list[str], max_per_feed: int = 10) -> tuple[list[NewsItem], list[str]]:
    """Собирает новости по темам. Возвращает (items, errors)."""
    items: list[NewsItem] = []
    errors: list[str] = []
    for key in topic_keys:
        spec = TOPICS.get(key)
        if not spec:
            errors.append(f"Неизвестная тема: {key}")
            continue
        for feed in spec["feeds"]:
            feed_items, error = fetch_feed(feed["url"], feed["name"], key, max_items=max_per_feed)
            if error:
                errors.append(error)
            items.extend(feed_items)

    seen: set[str] = set()
    deduped: list[NewsItem] = []
    for item in sorted(items, key=_sort_key, reverse=True):
        dedup_key = item.link or item.title
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        deduped.append(item)
    return deduped, errors
