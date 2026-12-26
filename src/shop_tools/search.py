"""Поиск товаров: WB (HTTP + fallback браузер), Ozon, Avito."""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

from shop_tools.client import (
    WBHTTPError,
    WbHttpClient,
    parse_wb_search_response,
    launch_browser,
)
from shop_tools.services import SERVICES


@dataclass
class ShopVariant:
    """Нормализованный вариант из выдачи."""
    service: str
    service_name: str
    title: str
    price_rub: float | None
    old_price_rub: float | None
    rating: float | None
    review_count: int
    delivery_eta: str
    availability: str
    url: str
    brand: str = ""
    confidence: float = 1.0  # уверенность в том, что данные консистентны
    errors: list[str] = field(default_factory=list)

    @property
    def price_text(self) -> str:
        if self.price_rub is None:
            return "цена недоступна"
        return f"{self.price_rub:,.0f} ₽".replace(",", " ")


def _human_delay(min_sec=0.5, max_sec=1.5):
    import time
    time.sleep(random.uniform(min_sec, max_sec))


def search_products(service_key: str, query: str, limit: int = 5) -> tuple[list[ShopVariant], list[str]]:
    """Поиск по сервису. Возвращает (variants, errors)."""
    errors: list[str] = []
    variants: list[ShopVariant] = []
    service = SERVICES.get(service_key)
    if not service:
        return [], [f"Неизвестный сервис: {service_key}"]

    if service_key == "wb":
        # WB: браузер — основной способ (HTTP-API блокируется анти-ботом);
        # fallback — приватный HTTP-API (работает, если сервис доступен)
        variants, b_errors = _wb_browser_search(service, query, limit)
        errors.extend(b_errors)
        if variants:
            return variants, errors
        try:
            client = WbHttpClient()
            for p in client.search(query, limit=limit):
                variants.append(
                    ShopVariant(
                        service=service_key,
                        service_name=service["name"],
                        title=p.name,
                        price_rub=p.price,
                        old_price_rub=p.old_price,
                        rating=p.rating,
                        review_count=p.review_count,
                        delivery_eta="",
                        availability=("в наличии" if p.total_quantity > 0 else "нет в наличии"),
                        url=p.url,
                        brand=p.brand,
                        confidence=0.9,
                    )
                )
            if variants:
                return variants, errors
        except Exception as exc:  # noqa: BLE001
            errors.append(f"HTTP-API WB: {exc}")
        return variants, errors

    # Браузерная ветка (Ozon/Avito)
    try:
        browser_variants, b_errors = _browser_search(service, query, limit)
        variants.extend(browser_variants)
        errors.extend(b_errors)
    except Exception as exc:  # noqa: BLE001
        errors.append(f"Браузерная ветка: {exc}")

    return variants, errors




def _wb_browser_search(service: dict, query: str, limit: int) -> tuple[list[ShopVariant], list[str]]:
    """Поиск WB через браузер: парсит .product-card целиком."""
    import urllib.parse
    import time
    import random

    errors: list[str] = []
    variants: list[ShopVariant] = []
    encoded = urllib.parse.quote(query)
    url = service["search_url"].format(query=encoded)

    pw, browser, context = launch_browser(headless=True, engine="chromium")
    try:
        page = context.new_page()
        page.set_default_timeout(25000)
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Не удалось загрузить страницу поиска: {exc}")
        page.wait_for_timeout(6000)

        cards = page.locator(".product-card")
        count = cards.count()
        if count == 0:
            errors.append("На странице поиска не найдено карточек товаров — сайт может быть защищён или офлайн.")
            return variants, errors

        for i in range(min(count, limit)):
            try:
                cards = page.locator(".product-card")
                card = cards.nth(i)

                name_el = card.locator("[data-testid='productName']")
                name = (name_el.inner_text() if name_el.count() else "").strip()

                rating_el = card.locator("[data-testid='catalogCardRating']")
                rating = None
                try:
                    if rating_el.count():
                        rating = float(re.search(r"[\d,.]+", rating_el.inner_text()).group(0).replace(",", "."))
                except Exception:  # noqa: BLE001
                    rating = None

                comments_el = card.locator("[data-testid='catalogCardCommentCount']")
                reviews = 0
                try:
                    if comments_el.count():
                        m = re.search(r"[\d\s]{1,}", comments_el.inner_text())
                        if m:
                            reviews = int(re.sub(r"[^\d]", "", m.group(0)) or "0")
                except Exception:  # noqa: BLE001
                    reviews = 0

                current_price = None
                try:
                    ins = card.locator("ins").first
                    if ins.count():
                        m = re.search(r"[\d\s\u00a0]+", ins.inner_text())
                        if m:
                            current_price = float(re.sub(r"[^\d]", "", m.group(0)) or "0")
                except Exception:  # noqa: BLE001
                    current_price = None

                old_price = None
                try:
                    del_el = card.locator("del").first
                    if del_el.count():
                        m = re.search(r"[\d\s\u00a0]+", del_el.inner_text())
                        if m:
                            old_price = float(re.sub(r"[^\d]", "", m.group(0)) or "0")
                except Exception:  # noqa: BLE001
                    old_price = None

                order_btn = card.locator("[data-testid='order-button']")
                delivery = ""
                availability = ""
                try:
                    if order_btn.count():
                        btn_text = order_btn.first.inner_text().strip()
                        delivery = btn_text[:80]
                        availability = "в наличии" if btn_text else ""
                except Exception:  # noqa: BLE001
                    pass

                link = card.locator("a[href*='/detail.aspx']")
                detail_url = ""
                try:
                    if link.count():
                        href = link.first.get_attribute("href") or ""
                        if href.startswith("http"):
                            detail_url = href
                        elif href:
                            detail_url = service["base_url"] + href
                except Exception:  # noqa: BLE001
                    detail_url = ""

                if not name:
                    continue

                variants.append(
                    ShopVariant(
                        service="wb",
                        service_name="Wildberries",
                        title=name,
                        price_rub=current_price,
                        old_price_rub=old_price if old_price and old_price > (current_price or 0) else None,
                        rating=rating,
                        review_count=reviews,
                        delivery_eta=delivery,
                        availability=availability or "в наличии",
                        url=detail_url,
                        brand="",
                        confidence=1.0 if current_price else 0.8,
                    )
                )
                time.sleep(random.uniform(0.2, 0.6))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"Карточка №{i + 1}: {exc}")
    finally:
        try:
            context.close()
        finally:
            try:
                browser.close()
            finally:
                pw.stop()
    return variants, errors


def _browser_search(service: dict, query: str, limit: int) -> tuple[list[ShopVariant], list[str]]:
    """Сбор через настоящий браузер (Playwright + anti-detection)."""
    import urllib.parse

    errors: list[str] = []
    variants: list[ShopVariant] = []
    encoded = urllib.parse.quote(query)
    search_url = service["search_url"].format(query=encoded)

    pw, browser, context = launch_browser(headless=True, engine="chromium")
    try:
        page = context.new_page()
        page.set_default_timeout(25000)
        try:
            page.goto(search_url, wait_until="domcontentloaded", timeout=60000)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Не удалось загрузить страницу поиска: {exc}")
            try:
                page.wait_for_timeout(3000)
            except Exception:  # noqa: BLE001
                pass
        _human_delay(2, 4)

        # дождаться карт товаров
        product_links: set[str] = set()
        for selector in (service.get("card_links") or []):
            try:
                page.wait_for_selector(selector, timeout=15000)
                break
            except Exception:  # noqa: BLE001
                continue

        for selector in (service.get("card_links") or []):
            try:
                found = page.eval_on_selector_all(
                    selector,
                    "els => els.map(e => e.href || '').filter(h => h.length > 10)",
                )
                if found:
                    for href in found:
                        href = str(href).split("?")[0]
                        if href and "/product/" in href and href not in product_links:
                            product_links.add(href)
                    if product_links:
                        break
            except Exception:  # noqa: BLE001
                continue

        # диагноз: если страница об ошибке — добавим настоящий текст
        try:
            diag = page.locator("body").inner_text(timeout=5000)[:200]
            if diag and ("нет соединения" in diag.lower() or "доступ ограничен" in diag.lower() or "ip" in diag.lower()):
                errors.append(f"Сайт отверг соединение: {diag.splitlines()[0] if diag.splitlines() else diag}")
        except Exception:  # noqa: BLE001
            pass

        # только сервис-домен
        domain = service["base_url"].replace("https://", "").replace("http://", "").split("/")[0]
        product_links = {
            link for link in product_links
            if ("/product/" in link or "/catalog/" in link or "/item/" in link)
            and (link.startswith("http") or domain in link)
        }
        if not product_links:
            if not errors:
                errors.append("В выдаче не найдено ссылок на товары (страница может быть защищена анти-ботом)")
            return variants, errors

        for link in list(product_links)[:limit]:
            try:
                page.goto(link, wait_until="domcontentloaded", timeout=45000)
                _human_delay(1, 2)
                variant = _parse_card_page(page, service, link)
                if variant:
                    variants.append(variant)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"Карточка {link}: {exc}")
    finally:
        try:
            context.close()
        finally:
            try:
                browser.close()
            finally:
                pw.stop()
    return variants, errors


def _parse_card_page(page, service: dict, link: str) -> ShopVariant | None:
    """Извлекает данные карточки товара (best-effort)."""
    domain = service["base_url"].replace("https://", "").replace("http://", "").split("/")[0]
    url = page.url if page.url.startswith("http") else service["base_url"] + link

    title = ""
    try:
        title = page.eval_on_selector(
            "h1",
            "el => (el && el.innerText || '').trim().slice(0, 200)",
        ) or ""
    except Exception:  # noqa: BLE001
        title = page.title() or ""

    body_text = ""
    try:
        body_text = page.locator("body").inner_text(timeout=8000) or ""
    except Exception:  # noqa: BLE001
        body_text = ""

    # цена: ищем паттерны ₽ с числами
    price = None
    for pat in (r"(\d[\d\s\u00a0]{2,9})\s*₽", r"(\d[\d\s\u00a0]{2,9})\s*руб"):
        m = re.search(pat, body_text)
        if m:
            num = re.sub(r"[^\d]", "", m.group(1))
            if num:
                price = float(num)
                break

    # рейтинг
    rating = None
    m = re.search(r"(\d+[,.]\d+)\s*\/\s*5", body_text)
    if m:
        try:
            rating = float(m.group(1).replace(",", "."))
        except ValueError:
            rating = None
    if rating is None:
        m = re.search(r"рейтинг[^\d]{0,12}(\d+[,.]\d+)", body_text, re.IGNORECASE)
        if m:
            try:
                rating = float(m.group(1).replace(",", "."))
            except ValueError:
                rating = None

    # количество отзывов
    review_count = 0
    m = re.search(r"(\d+)\s*(?:отзыв|оценок|мнений|оценок)", body_text, re.IGNORECASE)
    if m:
        try:
            review_count = int(m.group(1))
        except ValueError:
            review_count = 0

    delivery = ""
    m = re.search(r"(доставка[^.\n]{0,120})", body_text, re.IGNORECASE)
    if m:
        delivery = m.group(1).strip()[:120]

    if not title and not body_text:
        return None

    return ShopVariant(
        service=service["key"],
        service_name=service["name"],
        title=title or "(без названия)",
        price_rub=price,
        old_price_rub=None,
        rating=rating,
        review_count=review_count,
        delivery_eta=delivery,
        availability="",
        url=url,
        confidence=0.7 if title else 0.55,
    )
