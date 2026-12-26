"""HTTP-клиент WB приватного API + фабрика Playwright-сессий.

Источники:
- WB search API: glmn/wb-private-api (github.com/glmn/wb-private-api)
- WB search endpoint (v18): u-search.wb.ru/exactmatch/ru/common/v18/search
  (знаком по статье на Хабр «Парсинг цен и данных о товарах конкурентов на Wildberries»)
- Playwright anti-detection: статья Хабр «Парсим Ozon...» (Amvera, 2025)
"""

from __future__ import annotations

import glob
import os
import time
from dataclasses import dataclass

import httpx

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
)

# адреса WB-каталога (Moscow)
DEST_IDS = [-1257786]
DEST_REGIONS = "80,38,4,64,83,33,68,70,69,30,86,75,40,1,66,110,22,31,48,71,114"


def wb_query_id() -> str:
    t = int(time.time() * 1000)
    return f"qid{t}abc{t}"


@dataclass
class WbSearchProduct:
    """Нормализованный товар из выдачи WB."""
    id: int
    name: str
    brand: str
    supplier: str
    price: float           # цена в рублях (product, after discount)
    old_price: float | None
    rating: float | None
    review_count: int
    total_quantity: int
    url: str
    raw: dict


def _first_price(product: dict) -> float | None:
    """Цена товара берётся из sizes[0].price.product (в копейках → рубли)."""
    try:
        for size in product.get("sizes", []) or []:
            pz = (size or {}).get("price", {}) or {}
            # приоритет: afterSale (текущая цена) → product → basic
            for key in ("afterSale", "product", "basic"):
                val = pz.get(key)
                if val:
                    return float(val) / 100.0
    except Exception:  # noqa: BLE001
        return None
    return None


def parse_wb_search_response(data: dict) -> list[WbSearchProduct]:
    """Разбирает JSON ответа /exactmatch search (data.products)."""
    out: list[WbSearchProduct] = []
    for p in (data or {}).get("data", {}).get("products", []) or []:
        try:
            pid = int(p.get("id"))
        except (TypeError, ValueError):
            continue
        price = _first_price(p)
        out.append(
            WbSearchProduct(
                id=pid,
                name=str(p.get("name") or "").strip(),
                brand=str(p.get("brand") or "").strip(),
                supplier=str(p.get("supplier") or "").strip(),
                price=price,
                old_price=None,
                rating=_rating(p),
                review_count=_review_count(p),
                total_quantity=int(p.get("totalQuantity") or 0),
                url=f"https://www.wildberries.ru/catalog/0/detail.aspx?nm={pid}",
                raw=p,
            )
        )
    return out


def _rating(p: dict) -> float | None:
    for key in ("reviewRating", "rating", "supplierRating"):
        v = p.get(key)
        try:
            if v is not None:
                f = float(v)
                if f > 0:
                    return f
        except (TypeError, ValueError):
            continue
    return None


def _review_count(p: dict) -> int:
    for key in ("feedbacks", "nmFeedbacks"):
        v = p.get(key)
        try:
            if v is not None:
                return int(v)
        except (TypeError, ValueError):
            continue
    return 0


class WbHttpClient:
    """HTTP-клиент WB private API (поиск).

    Не требует авторизации для поиска. Не гарантирует доступность из-за
    анти-ботов WB (поиск может вернуть 403/498).
    """

    def __init__(self, dest: int | None = None, timeout: float = 30.0):
        self.dest = dest if dest is not None else DEST_IDS[0]
        self.timeout = timeout

    def search(self, query: str, limit: int = 10) -> list[WbSearchProduct]:
        import urllib.parse
        headers = {
            "User-Agent": USER_AGENT,
            "x-queryid": wb_query_id(),
            "referer": "https://www.wildberries.ru/catalog/0/search.aspx?search="
            + urllib.parse.quote(query),
            "origin": "https://www.wildberries.ru",
        }
        params = {
            "ab_testid": "new_benefit_sort",
            "appType": 1,
            "curr": "rub",
            "dest": self.dest,
            "inheritFilters": "false",
            "lang": "ru",
            "page": 1,
            "query": query,
            "resultset": "catalog",
            "sort": "popular",
            "spp": 30,
            "suppressSpellcheck": "false",
        }
        with httpx.Client(headers=headers, timeout=self.timeout, follow_redirects=True) as client:
            r = client.get(
                "https://u-search.wb.ru/exactmatch/ru/common/v18/search",
                params=params,
            )
        if r.status_code != 200:
            raise WBHTTPError(f"WB search API вернул HTTP {r.status_code}")
        return parse_wb_search_response(r.json())[:limit]


class WBHTTPError(RuntimeError):
    pass


def _find_firefox_executable() -> str | None:
    env = os.environ.get("PLAYWRIGHT_FIREFOX_PATH")
    if env and os.path.exists(env):
        return env
    matches = sorted(glob.glob("/home/pvmezencev/.cache/ms-playwright/firefox-*/firefox/firefox"))
    return matches[-1] if matches else None


def _find_chromium_executable() -> str | None:
    env = os.environ.get("PLAYWRIGHT_CHROMIUM_PATH")
    if env and os.path.exists(env):
        return env
    matches = sorted(glob.glob(
        "/home/pvmezencev/.cache/ms-playwright/chromium-*/chrome-linux64/chrome"
    ))
    return matches[-1] if matches else None


def launch_browser(headless: bool = True, engine: str = "chromium", user_data_dir: str | None = None):
    """Запускает браузерный контекст Playwright.

    Возвращает (playwright, browser, context).
    context — изолированный профиль; если указан user_data_dir — persistent профиль
    (куки/сессия сохраняются между запусками).
    """
    from playwright.sync_api import sync_playwright

    engine = (engine or "chromium").lower()
    pw = sync_playwright().start()
    args = [
        "--disable-blink-features=AutomationControlled",
        "--disable-dev-shm-usage",
        "--no-sandbox",
    ]
    if user_data_dir:
        # persistent_context — нужен только context, browser не отдельный
        context = pw.chromium.launch_persistent_context(
            user_data_dir,
            headless=headless,
            executable_path=_find_chromium_executable(),
            args=args,
            locale="ru-RU",
            timezone_id="Europe/Moscow",
            viewport={"width": 1920, "height": 1080},
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
            ),
        )
        context.add_init_script(
            """
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            Object.defineProperty(navigator, 'plugins', {
                get: () => [1, 2, 3, 4, 5]
            });
            """
        )
        return pw, context, context

    if engine == "firefox":
        path = _find_firefox_executable()
        browser = pw.firefox.launch(
            headless=headless,
            executable_path=path,
            args=["--disable-dev-shm-usage"],
        )
    else:
        path = _find_chromium_executable()
        browser = pw.chromium.launch(
            headless=headless,
            executable_path=path,
            args=args,
        )
    context = browser.new_context(
        locale="ru-RU",
        timezone_id="Europe/Moscow",
        viewport={"width": 1920, "height": 1080},
        user_agent=(
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
        ),
    )
    # маскировка автоматизации
    context.add_init_script(
        """
        Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
        Object.defineProperty(navigator, 'plugins', {
            get: () => [1, 2, 3, 4, 5]
        });
        """
    )
    return pw, browser, context
