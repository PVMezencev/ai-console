"""Конфигурация маркетплейсов/сервисов: URL, селекторы, поля.

Все адреса — внутренние ссылки на публичные страницы маркетплейсов;
секреты здесь не хранятся (они в .env).
"""

from __future__ import annotations

SERVICE_NAMES = {
    "wb": "Wildberries",
    "ozon": "Ozon",
    "avito": "Avito",
}

SERVICES: dict[str, dict] = {
    "wb": {
        "key": "wb",
        "name": "Wildberries",
        "base_url": "https://www.wildberries.ru",
        "search_url": "https://www.wildberries.ru/catalog/0/search.aspx?search={query}",
        "auth_url": "https://www.wildberries.ru/security/login",
        "requires_otp": True,  # WB.ID: телефон + одноразовый код — не обходится автоматически
        "search_api_url": "https://u-search.wb.ru/exactmatch/ru/common/v18/search",
        # Селекторы видимой части карточки (best-effort; сайты меняют разметку)
        "card_links": ["a[href*='/catalog/']", "a[href*='/product/']"],
        "cart_button": [
            "button:has-text('Добавить в корзину')",
            "button:has-text('В корзину')",
            "button[aria-label*='корзину' i]",
            "[data-testid='add-to-cart-button']",
            "[data-type='addToCart']",
        ],
        "login_fields": {
            "email": ["#email", "input[name='email']", "input[type='email']"],
            "password": ["#password", "input[name='password']", "input[type='password']"],
            "submit": [
                "button[type='submit']",
                "button:has-text('Войти')",
                "button:has-text('Войти')",
            ],
        },
        "use_http_api": True,
        "login_hint": "WB.ID (телефон + одноразовый код)",
    },
    "ozon": {
        "key": "ozon",
        "name": "Ozon",
        "base_url": "https://www.ozon.ru",
        "search_url": "https://www.ozon.ru/search/?text={query}",
        "auth_url": "https://www.ozon.ru/account/login",
        "requires_otp": False,
        "search_api_url": None,
        "card_links": ["a[href*='/product/']"],
        "cart_button": [
            "button:has-text('В корзину')",
            "[data-widget='addToCartButton']",
            "button[aria-label*='корзину' i]",
        ],
        "login_fields": {
            "email": ["input[name='login']", "input[type='email']", "input[name='phone']"],
            "password": ["input[name='password']", "input[type='password']"],
            "submit": ["button[type='submit']", "button:has-text('Войти')"],
        },
        "use_http_api": False,
    },
    "avito": {
        "key": "avito",
        "name": "Avito",
        "base_url": "https://www.avito.ru",
        "search_url": "https://www.avito.ru/search/?q={query}",
        "auth_url": "https://www.avito.ru/auth.html",
        "requires_otp": False,
        "search_api_url": None,
        "card_links": ["a[href*='/item/']"],
        "cart_button": [
            "button:has-text('В корзину')",
            "a:has-text('В корзину')",
            "[data-testid='cart-button']",
        ],
        "login_fields": {
            "email": ["input[name='phone']", "input[type='tel']", "input[name='login']"],
            "password": ["input[name='password']", "input[type='password']"],
            "submit": ["button[type='submit']", "button:has-text('Войти')"],
        },
        "use_http_api": False,
    },
}


def parse_service(text: str | None) -> str:
    """Парсит название сервиса: 'wb'/'ozon'/'avito'/'все'."""
    t = (text or "").strip().lower()
    aliases = {
        "wildberries": "wb", "wb": "wb", "вб": "wb",
        "ozon": "ozon", "озон": "ozon",
        "avito": "avito", "авито": "avito",
        "all": "all", "все": "all", "всё": "all", "all services": "all",
    }
    if t in aliases:
        return aliases[t]
    raise ValueError(f"Неизвестный сервис: «{text}». Доступны: wb, ozon, avito, all")


def show_services() -> str:
    return "; ".join(f"{k} — {v['name']}" for k, v in SERVICES.items())
