"""Форматирование результатов поиска цен для человека."""

from __future__ import annotations

from price_tools.search import ChainResult


def _fmt_price(p: float) -> str:
    if p == int(p):
        return f"{int(p)} ₽"
    return f"{p:.2f} ₽"


def format_chain_result(res: ChainResult, max_products: int = 10) -> str:
    """Одна сеть — в человекочитаемый блок."""
    lines = [f"### {res.label}"]
    if res.error:
        lines.append(f"  ⚠ {res.error}")
        return "\n".join(lines)

    if not res.products:
        lines.append("  Магазины найдены, но товары не найдены (или нет в наличии).")
        for s in res.stores[:3]:
            lines.append(f"  · {s.address or s.name} ({s.meters:.0f} м)")
        return "\n".join(lines)

    # Дешёвые доступные товары наверх.
    avail = [p for p in res.products if p.available]
    shown = (avail or res.products)[:max_products]
    for p in shown:
        mark = "✓" if p.available else "—"
        lines.append(f"  {mark} {_fmt_price(p.price)} — {p.name}")
        if p.store_address:
            lines.append(f"      {p.store_address}")
        if p.url:
            lines.append(f"      {p.url}")

    total = len(res.products)
    if total > len(shown):
        lines.append(f"  … и ещё {total - len(shown)}")
    return "\n".join(lines)


def format_results(results: list[ChainResult], category: str, city: str,
                   max_products: int = 10) -> str:
    """Все сети — в один отчёт."""
    header = f"Цены: {category} · {city}\n"
    blocks = [format_chain_result(r, max_products) for r in results]
    return header + "\n\n".join(blocks)


def cheapest(results: list[ChainResult], category: str, city: str) -> str:
    """Самые дешёвые доступные позиции по всем сетям."""
    all_products = []
    for res in results:
        if not res.ok:
            continue
        for p in res.products:
            if p.available:
                all_products.append((p.price, res.label, p.name, p.store_address, p.url))
    if not all_products:
        return f"Доступные позиции по «{category}» в {city} не найдены."
    all_products.sort(key=lambda x: x[0])
    lines = [f"Самые дешёвые: {category} · {city}"]
    for price, label, name, addr, url in all_products[:10]:
        lines.append(f"  {_fmt_price(price)} — {name} [{label}]")
        if addr:
            lines.append(f"      {addr}")
        if url:
            lines.append(f"      {url}")
    return "\n".join(lines)
