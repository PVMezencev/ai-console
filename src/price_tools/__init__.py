"""price_tools — поиск цен на товары в розничных сетях.

Модуль собирает цены по категориям (кофе, чай, без сахара и др.) в нескольких
магазинах: Магнит, Лента, АШАН, METRO, Пятёрочка, Перекрёсток.

Магазины без авторизации (прямые HTTP-запросы): Магнит, Лента, АШАН, METRO.
Магазины с веб-сессией (нужен вход): Пятёрочка, Перекрёсток — сессия снимается
командой `ai-prices login <магазин>`.
"""

from price_tools.search import (
    ChainUnavailable,
    Product,
    Store,
    search_prices,
)
from price_tools.tools import PRICE_TOOLS

__all__ = [
    "ChainUnavailable",
    "Product",
    "Store",
    "search_prices",
    "PRICE_TOOLS",
]
