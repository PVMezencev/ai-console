"""Инструменты для чат-агента (поисковая логика живёт в search.py)."""

from langchain_core.tools import tool

from web_tools.search import bing_search, format_results, yandex_search


@tool
def web_search(query: str, max_results: int = 5) -> str:
    """Быстрый веб-поиск (Bing, без браузера).

    Используй, когда пользователь спрашивает о текущих или свежих фактах:
    новости, цены, наличие товаров, факты о людях и организациях, текущие
    события. Инструмент возвращает заголовки, ссылки и сниппеты. Не вызывай,
    если пользователь спрашивает о чем-то, что можно узнать из документации
    или из самого проекта.
    """
    return _search(query, max_results, bing_search, "Bing")


@tool
def browser_web_search(query: str, max_results: int = 5) -> str:
    """Поиск через браузер (Яндекс, Playwright/Firefox).

    Используй, когда быстрый HTTP-поиск (``web_search``) не дал ничего
    подходящего, когда нужен Яндекс/русский поиск, или когда результат
    требует JavaScript. Запускает headless-браузер; при капче или ошибках
    возвращает понятное сообщение.
    """
    return _search(query, max_results, yandex_search, "Яндекс")


WEB_TOOLS = [web_search, browser_web_search]


def _search(query, max_results, func, source):
    try:
        results = func(query, max_results)
        return format_results(results, query, source)
    except Exception as exc:  # noqa: BLE001 — инструменты не должны падать
        return f"Поиск ({source}) не удался: {exc}"
