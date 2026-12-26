"""Источники новостей: темы → RSS-ленты.

Все ленты — проверенные, стабильные HTTP/XML-источники. Социальные сети
(VK/Telegram) сюда не включены: их публичные страницы требуют браузерного
входа и стабильно блокируют авто-доступ.
"""

from __future__ import annotations

TOPICS: dict[str, dict] = {
    "politics": {
        "label": "Политика",
        "aliases": ["политика", "политике", "politics", "political", "политики"],
        "feeds": [
            {"name": "КоммерсантЪ (политика)", "url": "https://www.kommersant.ru/rss/section-politics.xml"},
        ],
    },
    "economy": {
        "label": "Экономика",
        "aliases": ["экономика", "эконом", "economy", "economic", "экономика и финансы"],
        "feeds": [
            {"name": "Коммерсант (экономика)", "url": "https://www.kommersant.ru/rss/section-economics.xml"},
        ],
    },
    "it": {
        "label": "ИТ и хайтек",
        "aliases": ["ит", "ии", "it", "tech", "хайтек", "хай-тек", "технолог", "tech", "тех"],
        "feeds": [
            {"name": "Хабр", "url": "https://habr.com/rss/all/"},
            {"name": "VC.ru", "url": "https://vc.ru/rss/"},
        ],
    },
}

# Алиасы для «все темы»
ALL_ALIASES = ["all", "все", "все темы", "all topics", "everything", "вся", "за все"]

ALL_TOPICS = list(TOPICS)


def parse_topic(text: str) -> str:
    """Парсит название темы: 'политика', 'экономика', 'it', 'все' → ключ темы."""
    t = (text or "").strip().lower()
    if t in ALL_ALIASES:
        return "all"
    for key, spec in TOPICS.items():
        if t == key or t in spec["aliases"]:
            return key
    raise ValueError(f"Неизвестная тема: «{text}». Доступны: {', '.join(list(TOPICS) + ['all'])}")
