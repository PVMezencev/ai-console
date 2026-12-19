"""Standalone CLI для поиска цен в розничных сетях."""

from __future__ import annotations

import argparse
import sys

from price_tools import config
from price_tools.tools import (
    chains_status_text,
    compare_cheapest_report,
    search_prices_report,
)


def _parse_chains(value: str | None) -> list[str] | None:
    if not value:
        return None
    chains = [c.strip() for c in value.split(",") if c.strip()]
    unknown = [c for c in chains if c not in config.CHAINS]
    if unknown:
        raise SystemExit(f"Неизвестные сети: {', '.join(unknown)}. "
                         f"Доступно: {', '.join(config.CHAINS)}")
    return chains


def cmd_search(args) -> int:
    print(search_prices_report(
        args.category, args.city, args.lat, args.lng,
        chains=_parse_chains(args.chains), max_stores=args.max_stores,
        max_products=args.max_products,
    ))
    return 0


def cmd_compare(args) -> int:
    print(compare_cheapest_report(
        args.category, args.city, args.lat, args.lng,
        chains=_parse_chains(args.chains), max_stores=args.max_stores,
    ))
    return 0


def cmd_login(args) -> int:
    from price_tools.login import LoginError, capture_session
    try:
        capture_session(args.chain, wait_seconds=args.wait)
    except LoginError as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        return 1
    return 0


def cmd_status(_args) -> int:
    print(chains_status_text())
    return 0


def cmd_chains(_args) -> int:
    for chain, meta in config.CHAINS.items():
        mode = "нужна сессия" if meta["needs_session"] else "без входа"
        print(f"{chain:14} {meta['label']:14} {mode}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-prices",
        description="Поиск цен на товары в розничных сетях "
                    "(Магнит, Лента, АШАН, METRO, Пятёрочка, Перекрёсток).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add_search_args(p):
        p.add_argument("category", help="категория: кофе, чай, без сахара, …")
        p.add_argument("--city", required=True, help="город, например «Москва»")
        p.add_argument("--lat", type=float, required=True, help="широта точки")
        p.add_argument("--lng", type=float, required=True, help="долгота точки")
        p.add_argument("--chains", help="через запятую: magnit,lenta,… (по умолчанию все)")
        p.add_argument("--max-stores", type=int, default=5, help="магазинов на сеть (по умолч. 5)")

    p_search = sub.add_parser("search", help="найти цены по категории")
    add_search_args(p_search)
    p_search.add_argument("--max-products", type=int, default=10,
                          help="сколько товаров показывать на сеть (по умолч. 10)")
    p_search.set_defaults(func=cmd_search)

    p_compare = sub.add_parser("compare", help="сравнить самые дешёвые по всем сетям")
    add_search_args(p_compare)
    p_compare.set_defaults(func=cmd_compare)

    p_login = sub.add_parser("login", help="снять веб-сессию магазина (вход в браузере)")
    p_login.add_argument("chain", choices=["pyaterochka", "perekrestok"],
                        help="магазин для входа")
    p_login.add_argument("--wait", type=int, default=900,
                        help="сколько секунд ждать вход (по умолч. 900)")
    p_login.set_defaults(func=cmd_login)

    p_status = sub.add_parser("status", help="статус сетей и сессий")
    p_status.set_defaults(func=cmd_status)

    p_chains = sub.add_parser("chains", help="список доступных сетей")
    p_chains.set_defaults(func=cmd_chains)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
