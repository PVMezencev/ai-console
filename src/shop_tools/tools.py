"""Инструменты для чат-агента: поиск и заказ товаров."""

from __future__ import annotations

from langchain_core.tools import tool

from shop_tools.analyze import analyze_variants, build_report
from shop_tools.services import SERVICES, parse_service, show_services
from shop_tools.search import search_products
from shop_tools.cart import add_to_cart as _add_to_cart


@tool
def shop_search(query: str, service: str = "wb", limit: int = 5) -> str:
    """Поиск товаров на Wildberries / Ozon / Avito с LLM-анализом вариантов.

    Используй, когда пользователь хочет найти/заказать товар, сравнить
    цены или выбрать между вариантами. Возвращает варианты с ценами,
    рейтингом и отзывами и рекомендацию.

    service: "wb" / "ozon" / "avito" / "all" (все три).
    query: поиск (например, "наушники", "смартфон").

    WB: работает через настоящий браузер (анти-детект). Ozon/Avito:
    тот же механизм, но могут быть недоступны (IP/региональные ограничения).
    """
    return _shop_search(query, service, limit)


@tool
def shop_add_to_cart(service: str, product_url: str) -> str:
    """Добавить выбранный товар в корзину (авторизация из .env).

    ВАЖНО: площадки проверяются анти-ботами и требуют реального браузера.
    Тут нет автозаполнения формы без необходимости и нет оплаты — только
    добавление в корзину. При капче/2FA инструмент остановится.

    service: "wb" / "ozon" / "avito".
    product_url: полная ссылка на карточку товара.

    Авторизация: WB — через WB.ID (телефон + код), поэтому нужен один ручной
    вход в браузере (профиль .shop_profile/ сохраняется). Ozon/Avito —
    форма входа из .env (Ozon_LOGIN/OZON_PASSWORD). Инструмент не оплачивает
    заказ — только добавляет в корзину.
    """
    return _shop_add_to_cart(service, product_url)


SHOP_TOOLS = [shop_search, shop_add_to_cart]


def _shop_search(query: str, service: str, limit: int) -> str:
    try:
        parsed = parse_service(service)
    except ValueError as exc:
        return f"Не удалось понять сервис «{service}». {exc}"

    limit = max(1, min(int(limit or 5), 15))
    query = (query or "").strip()
    if not query:
        return "Задание запроса не задано: укажите, что ищем."

    if parsed == "all":
        sections = []
        errors_all: list[str] = []
        for key in SERVICES:
            variants, errors = search_products(key, query, limit=limit)
            service_name = SERVICES[key]["name"]
            analysis = analyze_variants(query, service_name, variants) if variants else None
            report = build_report(query, service_name, variants, analysis, errors)
            sections.append(report)
            errors_all.extend(f"[{service_name}] {e}" for e in errors)
        header = "🛍 Поиск «{q}» — все сервисы".format(q=query)
        return header + "\n\n" + "\n\n".join(sections)

    service_name = SERVICES[parsed]["name"]
    variants, errors = search_products(parsed, query, limit=limit)
    analysis = analyze_variants(query, service_name, variants) if variants else None
    report = build_report(query, service_name, variants, analysis, errors)
    return report


def _shop_add_to_cart(service: str, product_url: str) -> str:
    service = (service or "").strip().lower()
    try:
        parsed = parse_service(service)
    except ValueError as exc:
        return f"Не удалось понять сервис «{service}». {exc}"
    if parsed == "all":
        return "Для добавления в корзину укажите один сервис (wb/ozon/avito)."

    url = (product_url or "").strip()
    if not url.startswith("http"):
        return "Нужен полный URL карточки товара (например https://.../catalog/...)."

    result = _add_to_cart(parsed, url)
    status = result.get("status", "")
    message = result.get("message", "Не удалось добавить в корзину.")
    if result.get("ok"):
        return "✅ " + message
    if status in ("needs_login", "needs_otp", "captcha", "login_required"):
        return "⚠️ " + message
    return "❌ " + message
