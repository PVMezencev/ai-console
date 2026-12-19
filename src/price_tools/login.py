"""Снимок веб-сессии магазина (вход через браузер).

Для магазинов, требующих авторизации (Пятёрочка, Перекрёсток), нужно снять
cookies и auth-заголовки из браузера после ручного входа. Модуль запускает
Chromium (Playwright), пользователь входит по номеру телефона + SMS-коду,
а скрипт перехватывает запросы к API магазина и сохраняет сессию.

Playwright — опциональная зависимость: нужна только для этой функции.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from price_tools import config


class LoginError(RuntimeError):
    """Ошибка снятия сессии."""


# API-префиксы, по которым распознаются запросы магазина (для перехвата).
_CAPTURE = {
    "pyaterochka": {
        "start_url": "https://5ka.ru",
        "api_prefix": "/api/",
        "needs_headers": False,  # Пятёрочке достаточно cookies
    },
    "perekrestok": {
        "start_url": "https://www.perekrestok.ru",
        "api_prefix": "/api/customer/",
        "needs_headers": True,   # Перекрёстку нужны cookies + auth-заголовки
    },
}

_AUTH_HEADERS = {"auth", "authorization", "x-app-version", "x-device-id", "x-platform"}


def _playwright():
    try:
        from playwright.sync_api import sync_playwright
        return sync_playwright
    except ImportError as e:  # noqa: BLE001
        raise LoginError(
            "Playwright не установлен. Установите: uv add playwright && "
            "uv run playwright install chromium"
        ) from e


def capture_session(chain: str, wait_seconds: int = 900) -> Path:
    """Запускает браузер и снимает сессию магазина.

    Пользователь вручную входит в браузере (телефон + SMS). Скрипт ждёт до
    ``wait_seconds`` секунд, пока не увидит успешный запрос к API магазина,
    затем сохраняет cookies и заголовки в файл сессии.
    """
    if chain not in _CAPTURE:
        raise LoginError(f"Сессию можно снять только для: {', '.join(_CAPTURE)}")
    spec = _CAPTURE[chain]
    sync_playwright = _playwright()

    profile_dir = config.SESSIONS_DIR / f"pw_profile_{chain}"
    profile_dir.parent.mkdir(parents=True, exist_ok=True)

    captured: dict = {"headers": {}}
    got_api = {"ok": False}

    def on_response(resp):
        if got_api["ok"]:
            return
        url = resp.url
        if spec["api_prefix"] not in url:
            return
        if resp.status >= 400:
            return
        if spec["needs_headers"]:
            for k, v in resp.request.headers.items():
                if k.lower() in _AUTH_HEADERS:
                    captured["headers"][k] = v
        got_api["ok"] = True

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir),
            headless=False,
            viewport={"width": 1280, "height": 800},
            locale="ru-RU",
            args=["--disable-blink-features=AutomationControlled"],
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.on("response", on_response)
        page.goto(spec["start_url"], wait_until="domcontentloaded")

        print(f"→ Откройте браузер и войдите в «{config.CHAINS[chain]['label']}» "
              f"(телефон + SMS-код).", file=sys.stderr)
        print(f"→ Жду до {wait_seconds} с, пока не увижу запрос к API…", file=sys.stderr)

        deadline = time.time() + wait_seconds
        while not got_api["ok"] and time.time() < deadline:
            time.sleep(1)

        if not got_api["ok"]:
            ctx.close()
            raise LoginError(
                "Не удалось снять сессию: не увидено успешного запроса к API. "
                "Войдите в браузере и повторите."
            )

        cookies = ctx.cookies()
        ctx.close()

    config.SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    out = config.session_path(chain)
    payload = {
        "chain": chain,
        "captured_at": int(time.time()),
        "cookies": cookies,
        "headers": captured["headers"],
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✓ Сессия сохранена: {out} "
          f"(cookies={len(cookies)}, headers={len(captured['headers'])})", file=sys.stderr)
    return out


def session_status(chain: str) -> dict:
    """Состояние сессии магазина: есть ли файл, когда снят, сколько cookies."""
    path = config.session_path(chain)
    if not path.exists():
        return {"chain": chain, "present": False, "path": str(path)}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {
            "chain": chain,
            "present": True,
            "path": str(path),
            "captured_at": data.get("captured_at"),
            "cookies": len(data.get("cookies", [])),
            "headers": len(data.get("headers", {})),
        }
    except (OSError, json.JSONDecodeError):
        return {"chain": chain, "present": True, "path": str(path), "error": "повреждена"}
