"""Конфигурация поиска цен: константы, категории, пути к сессиям."""

import os
from pathlib import Path

# Единый User-Agent для всех запросов (как в исходном клиенте).
USER_AGENT = "ShopPrices/1.0"

# Магазинные заголовки Магнита (нужны только ему).
MAGNIT_HEADERS = {"x-client-name": "magnit", "x-device-platform": "Web"}

# Каталог сессий магазинов, требующих входа (Пятёрочка, Перекрёсток).
# По умолчанию — в домашнем каталоге, чтобы не попадать в репозиторий.
SESSIONS_DIR = Path(
    os.getenv("PRICE_SESSIONS_DIR", str(Path.home() / ".ai-console" / "price-sessions"))
)

# Таймауты HTTP-запросов (connect, read), секунды.
TIMEOUT = 25.0

# Категории → поисковые термины и пост-фильтры.
# term — что передавать в поиск; keep(name) -> bool — оставить ли товар.
# Шумовые слова: техника и посуда, которые ловит текстовый поиск.
_CAFFE_BAD = ("кофеварк", "кофейник", "кофемолк", "кофемашин", "кофе-машин",
              "ложк", "чашк", "кружк", "стакан", "посуд", "фильтр", "капсул",
              "молотил", "древесн", "губк")
_TEA_BAD = ("чайник", "чайничк", "ложк", "чашк", "кружк", "стакан", "посуд",
            "фильтр", "губк")


def _keep_coffee(name: str) -> bool:
    n = name.lower()
    if not ("коф" in n or "эспрессо" in n or "капучино" in n or "латте" in n):
        return False
    return not any(b in n for b in _CAFFE_BAD)


def _keep_tea(name: str) -> bool:
    n = name.lower()
    if "чай" not in n:
        return False
    return not any(b in n for b in _TEA_BAD)


def _keep_nosugar(name: str) -> bool:
    n = name.lower()
    return ("без сахар" in n or "без добавл" in n) and "посуд" not in n


CATEGORIES = {
    "кофе": {"term": "кофе", "keep": _keep_coffee},
    "coffee": {"term": "кофе", "keep": _keep_coffee},
    "чай": {"term": "чай", "keep": _keep_tea},
    "tea": {"term": "чай", "keep": _keep_tea},
    "без сахара": {"term": "без сахара", "keep": _keep_nosugar},
    "nosugar": {"term": "без сахара", "keep": _keep_nosugar},
}

# Все доступные сети. needs_session — нужен ли снимок веб-сессии.
CHAINS = {
    "magnit": {"label": "Магнит", "needs_session": False},
    "lenta": {"label": "Лента", "needs_session": False},
    "auchan": {"label": "АШАН", "needs_session": False},
    "metro": {"label": "METRO", "needs_session": False},
    "pyaterochka": {"label": "Пятёрочка", "needs_session": True},
    "perekrestok": {"label": "Перекрёсток", "needs_session": True},
}


def resolve_category(category: str) -> tuple[str, object]:
    """Возвращает (term, keep_fn) для категории.

    Если категория неизвестна — используем её как поисковый термин без фильтра.
    """
    key = category.strip().lower()
    if key in CATEGORIES:
        return CATEGORIES[key]["term"], CATEGORIES[key]["keep"]
    # Неизвестная категория — ищем как есть, без пост-фильтра.
    return category.strip(), (lambda name: True)


def session_path(chain: str) -> Path:
    """Путь к файлу сессии магазина."""
    return SESSIONS_DIR / f"session_{chain}.json"
