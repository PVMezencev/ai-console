"""Инструменты для чат-агента: поиск цен в розничных сетях.

Чистая логика вынесена в функции без декоратора; `@tool`-обёртки и CLI
используют одни и те же функции.
"""

from __future__ import annotations

from langchain_core.tools import tool

from price_tools import config
from price_tools.formatting import cheapest, format_results
from price_tools.login import session_status
from price_tools.search import search_prices


# --------------------------------------------------------------------------- #
# Чистая логика (используется и агентами, и CLI)
# --------------------------------------------------------------------------- #
def search_prices_report(
    category: str,
    city: str,
    lat: float,
    lng: float,
    chains: list[str] | None = None,
    max_stores: int = 5,
    max_products: int = 10,
) -> str:
    """Отчёт с ценами по категории в каждой сети."""
    results = search_prices(
        category=category, city=city, lat=lat, lng=lng,
        chains=chains, max_stores=max_stores,
    )
    return format_results(results, category, city, max_products=max_products)


def compare_cheapest_report(
    category: str,
    city: str,
    lat: float,
    lng: float,
    chains: list[str] | None = None,
    max_stores: int = 5,
) -> str:
    """Самые дешёвые доступные позиции по всем сетям."""
    results = search_prices(
        category=category, city=city, lat=lat, lng=lng,
        chains=chains, max_stores=max_stores,
    )
    return cheapest(results, category, city)


def chains_status_text() -> str:
    """Статус доступности сетей и сессий."""
    lines = ["Доступность сетей для поиска цен:"]
    for chain, meta in config.CHAINS.items():
        label = meta["label"]
        if not meta["needs_session"]:
            lines.append(f"  {label} — работает без входа")
        else:
            st = session_status(chain)
            if st.get("present"):
                lines.append(
                    f"  {label} — сессия есть "
                    f"(cookies={st.get('cookies', 0)}, снята {st.get('captured_at')})"
                )
            else:
                lines.append(f"  {label} — нужна сессия: ai-prices login {chain}")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Обёртки для чат-агента
# --------------------------------------------------------------------------- #
@tool
def search_product_prices(
    category: str,
    city: str,
    lat: float,
    lng: float,
    chains: list[str] | None = None,
    max_stores: int = 5,
) -> str:
    """Найти цены на товары категории в розничных сетях рядом с точкой.

    Используй этот инструмент, когда пользователь спрашивает о ценах в
    магазинах: «сколько стоит кофе в Магните», «сравни цены на чай»,
    «где дешевле без сахара» и т.п.

    Параметры:
    - category — категория: «кофе», «чай», «без сахара» (или произвольный термин);
    - city — город (например, «Москва»);
    - lat, lng — координаты точки (широта, долгота), вокруг которой искать;
    - chains — список сетей (по умолчанию все): magnit, lenta, auchan, metro,
      pyaterochka, perekrestok;
    - max_stores — сколько магазинов проверять в каждой сети (по умолчанию 5).

    Пятёрочка и Перекрёсток требуют снятой сессии (ai-prices login); если её
    нет, по этим сетям вернётся предупреждение, а остальные отработают.
    """
    return search_prices_report(
        category, city, lat, lng, chains=chains, max_stores=max_stores)


@tool
def compare_cheapest_prices(
    category: str,
    city: str,
    lat: float,
    lng: float,
    chains: list[str] | None = None,
    max_stores: int = 5,
) -> str:
    """Сравнить и показать самые дешёвые доступные позиции по всем сетям.

    Используй, когда пользователь хочет сравнение: «где дешевле кофе»,
    «сравни цены на чай между магазинами». Возвращает отсортированный список
    самых дешёвых доступных товаров со всех запрошенных сетей.
    """
    return compare_cheapest_report(
        category, city, lat, lng, chains=chains, max_stores=max_stores)


@tool
def price_chains_status() -> str:
    """Статус доступности сетей и сессий для поиска цен.

    Используй, когда пользователь спрашивает, в каких магазинах можно искать
    цены, или что нужно настроить (например, «чтобы работал Перекрёсток»).
    Показывает, какие сети работают без входа, а какие требуют снятую сессию,
    и снята ли сессия.
    """
    return chains_status_text()


PRICE_TOOLS = [search_product_prices, compare_cheapest_prices, price_chains_status]
