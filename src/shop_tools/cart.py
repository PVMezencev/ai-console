"""Добавление выбранного товара в корзину через настоящий браузер.

Честная модель авторизации:
- WB — вход через WB.ID (телефон + одноразовый код), не обходится через форму:
  инструмент обнаруживает текущий статус входа и сообщает пользователю, куда идти.
- Ozon/Avito — если учетные данные есть в .env, инструмент заполняет форму входа;
  капча/2FA остановит автоматический поток (ручное подтверждение).
- Профиль браузера сохраняется (.shop_profile/<service>/), чтобы после ручного
  логина сессия переживала перезапуски.
- Инструмент не оплачивает и не завершает заказ — только добавляет в корзину.
"""

from __future__ import annotations

import os
from pathlib import Path

from shop_tools.services import SERVICES

PROFILE_DIR = Path(".shop_profile")

_LOGIN_MARKERS = [
    "Войти", "Войдите", "Вход", "Авторизоваться", "Войти в аккаунт",
    "Войти в WB", "Войдите с WB",
]


def _service_creds(service_key: str) -> dict:
    prefix = service_key.upper()
    email = os.environ.get(f"{prefix}_LOGIN") or os.environ.get(f"{prefix}_EMAIL")
    password = os.environ.get(f"{prefix}_PASSWORD")
    return {"email": email, "password": password}


def _is_logged_in(page) -> bool:
    """Эвристика: если URL вести/вх или есть маркер входа — не авторизованы."""
    try:
        url = page.url.lower()
        if "/login" in url or "/auth" in url or "id.wb.ru" in url:
            return False
        for marker in _LOGIN_MARKERS:
            loc = page.locator(f"text={marker}").first
            if loc.count() and loc.is_visible():
                return False
        return True
    except Exception:  # noqa: BLE001
        return False


def _find_login_field(page, selectors: list[str]):
    for sel in selectors:
        try:
            el = page.locator(sel).first
            el.wait_for(state="visible", timeout=12000)
            if el.count():
                return el
        except Exception:  # noqa: BLE001
            continue
    return None


def _human_delay(min_sec=0.5, max_sec=1.5):
    import random, time
    time.sleep(random.uniform(min_sec, max_sec))


def _auto_login(page, service: dict, creds: dict, errors: list[str]) -> bool:
    """Автозаполнение формы входа (только формальные сервисы)."""
    email_el = _find_login_field(page, service.get("login_fields", {}).get("email", []))
    password_el = _find_login_field(page, service.get("login_fields", {}).get("password", []))
    submit_el = None
    for sel in service.get("login_fields", {}).get("submit", []):
        try:
            el = page.locator(sel).first
            el.wait_for(state="visible", timeout=5000)
            submit_el = el
            break
        except Exception:  # noqa: BLE001
            continue
    if not email_el or not password_el:
        errors.append("Не нашли поля входа — форма не найдена или сайт защищает вход.")
        return False
    try:
        email_el.fill(creds["email"])
        password_el.fill(creds["password"])
    except Exception as exc:  # noqa: BLE001
        errors.append(f"Не удалось заполнить поля: {exc}")
        return False
    try:
        if submit_el:
            submit_el.click()
        else:
            password_el.press("Enter")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"Не удалось отправить форму: {exc}")
        return False
    try:
        page.wait_for_timeout(4000)
    except Exception:  # noqa: BLE001
        pass
    return _is_logged_in(page)


def add_to_cart(service_key: str, product_url: str, headless: bool = True) -> dict:
    """Добавляет товар в корзину. Возвращает {ok, status, message}."""
    service = SERVICES.get(service_key)
    if not service:
        return {"ok": False, "status": "not_found", "message": f"Неизвестный сервис: {service_key}"}

    errors: list[str] = []
    creds = _service_creds(service_key)

    from shop_tools.client import launch_browser

    pw, context, context = launch_browser(
        headless=headless, engine="chromium", user_data_dir=str(PROFILE_DIR / service_key)
    )
    try:
        page = context.new_page()
        page.set_default_timeout(25000)

        # страница входа
        try:
            page.goto(service.get("auth_url") or service["base_url"], wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2500)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Не удалось открыть страницу входа: {exc}")

        # анти-капча: проверяем, нет ли капчи
        try:
            cap = page.locator("iframe[src*='captcha'], iframe[src*='recaptcha']").count()
            if cap:
                errors.append("Обнаружена капча — подтвердите её вручную в открытом браузере.")
                return {
                    "ok": False, "status": "captcha",
                    "message": f"{service['name']}: капча на странице входа. Откройте браузер и решите её вручную (не нажимайте Enter, попробуйте позже).",
                }
        except Exception:  # noqa: BLE001
            pass

        already_in = _is_logged_in(page)
        if not already_in:
            if service.get("requires_otp"):
                return {
                    "ok": False, "status": "needs_otp",
                    "message": (
                        f"{service['name']}: {service.get('login_hint', 'входная форма')} — "
                        "требуется ручная авторизация в браузере. "
                        "Авторизуйтесь один раз: профиль .shop_profile/ сохраняется между запусками, затем попробуйте снова."
                    ),
                }
            if creds.get("email") and creds.get("password"):
                auto_ok = _auto_login(page, service, creds, errors)
                if auto_ok:
                    already_in = True
                else:
                    return {
                        "ok": False, "status": "not_authorized",
                        "message": "Не удалось авторизоваться в " + service["name"] + ". " + (" | ".join(errors) if errors else "Неизвестная ошибка."),
                    }
            else:
                return {
                    "ok": False, "status": "needs_login",
                    "message": (
                        f"{service['name']}: требуются авторизация. "
                        f"Введите {service_key.upper()}_LOGIN и {service_key.upper()}_PASSWORD в .env, "
                        "либо авторизуйтесь в браузере (профиль .shop_profile/), затем повторите."
                    ),
                }

        # переход на товар
        try:
            page.goto(product_url, wait_until="domcontentloaded", timeout=60000)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Не удалось открыть товар: {exc}")
            return {"ok": False, "status": "product_not_found", "message": "Не удалось открыть страницу товара."}

        # клик по кнопке «В корзину»
        btn = None
        for sel in service.get("cart_button") or []:
            try:
                el = page.locator(sel).first
                el.wait_for(state="visible", timeout=10000)
                btn = el
                break
            except Exception:  # noqa: BLE001
                continue
        if not btn:
            return {
                "ok": False, "status": "button_not_found",
                "message": f"Не найдена кнопка «В корзину» — сайт мог изменить разметку или товара нет в наличии.",
            }
        try:
            btn.click()
            page.wait_for_timeout(3500)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Клик не подтвердился: {exc}")
            return {"ok": False, "status": "click_not_confirmed", "message": "Не удалось добавить в корзину."}

        # подтверждение: тост/баннер «в корзину» ИЛИ отсутствие перехода на страницу входа
        try:
            url_after = page.url.lower()
            if "/login" in url_after or "id.wb.ru" in url_after:
                return {
                    "ok": False, "status": "login_required",
                    "message": "После клика открылась страница входа — требуются WB.ID / повторная авторизация.",
                }
        except Exception:  # noqa: BLE001
            pass
        try:
            toast = page.locator("text=Добавлено в корзину, text=Товар добавлен, text=в корзине").first
            toast.wait_for(state="visible", timeout=5000)
            return {"ok": True, "status": "added", "message": f"Товар добавлен в корзину ({service['name']})."}
        except Exception:  # noqa: BLE001
            pass
        return {
            "ok": False, "status": "added_unconfirmed",
            "message": f"Нажали «В корзину», но подтверждение не увидели и страница не ушла на вход — проверьте корзину на сайте ({service['name']}).",
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "status": "browser_error", "message": f"Ошибка браузера: {exc}"}
    finally:
        try:
            context.close()
        finally:
            pw.stop()
