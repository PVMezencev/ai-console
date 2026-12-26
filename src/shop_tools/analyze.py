"""LLM-анализ вариантов по рейтингу, отзывам и цене."""

from __future__ import annotations

import json
import re

from shop_tools.search import ShopVariant


def _clean(text: str, limit: int = 500) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()[:limit]


def _first_json_object(text: str) -> dict | None:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text[text.find("{"):])
    except Exception:
        pass
    # выдираем первый сбалансированный объект
    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start:i + 1])
                except json.JSONDecodeError:
                    return None
    return None


def build_analysis_prompt(query: str, service_name: str, variants: list[ShopVariant]) -> str:
    lines = [
        "Ты — независимый покупательский консультант. Даны варианты товара из сервиса " + service_name + ".",
        "Не утверждай ничего, чего нет в данных (цена, доставка, рейтинг, количество отзывов — передавай как есть).",
        "",
        "Верни ТОЛЬКО валидный JSON-объект (без маркдауна):",
        '{"recommend_index": <номер> или null, "reason": "<1-2 предложения почему>", "cautions": "<что проверить перед покупкой>"}',
        "",
        f"Запрос: {query}",
        "Варианты:",
    ]
    for i, v in enumerate(variants, 1):
        rating = f"{v.rating}" if v.rating is not None else "нет данных"
        reviews = v.review_count if v.review_count else "нет данных"
        lines.append(
            f"{i}. {v.title} | цена: {v.price_text} | рейтинг: {rating} | отзывы: {reviews} | "
            f"доставка: {v.delivery_eta or 'нет данных'} | наличие: {v.availability or 'нет данных'} | "
            f"бренд: {v.brand or 'нет данных'} | уверенность данных: {v.confidence:.2f}"
        )
    return "\n".join(lines)


def analyze_variants(query: str, service_name: str, variants: list[ShopVariant]) -> dict | None:
    """Один LLM-вызов. При ошибке/невалидина возвращает None."""
    if not variants:
        return None
    try:
        from ai_console.llm import get_llm
        prompt = build_analysis_prompt(query, service_name, variants)
        response = get_llm().invoke(prompt)
        text = response.content if isinstance(response.content, str) else str(response.content)
        return _first_json_object(text)
    except Exception:  # noqa: BLE001
        return None


def format_variant(i: int, v: ShopVariant) -> str:
    rating = f"{v.rating}" if v.rating is not None else "—"
    reviews = f"{v.review_count}" if v.review_count else "—"
    old = f" (было {v.old_price_rub:,.0f} ₽)".replace(",", " ") if v.old_price_rub else ""
    lines = [
        f"{i}. {v.title}",
        f"   цена: {v.price_text}{old} · рейтинг: {rating} · отзывов: {reviews}",
        f"   доставка: {v.delivery_eta or 'нет данных'} · наличие: {v.availability or 'нет данных'}",
        f"   источник: {v.service_name} · {v.url}",
    ]
    if v.brand:
        lines.append(f"   бренд: {v.brand}")
    if v.confidence < 0.8:
        lines.append("   ⚠️ данные собраны неполностью — проверь на карточке товара")
    return "\n".join(lines)


def build_report(query: str, service_name: str, variants: list[ShopVariant],
                 analysis: dict | None, errors: list[str] | None = None) -> str:
    from datetime import datetime

    lines = [
        f"🛍 Поиск «{query}» — {service_name}",
        f"Собрано: {datetime.now().astimezone().strftime('%d.%m.%Y %H:%M')} · вариантов: {len(variants)}",
        "",
    ]
    if not variants:
        lines.append("Ничего не найдено.")
        if errors:
            lines.extend(f"⚠️ {e}" for e in errors)
        return "\n".join(lines)

    for i, v in enumerate(variants, 1):
        lines.append(format_variant(i, v))
        lines.append("")

    if analysis is None:
        lines.append("⚠️ LLM-анализ недоступен — варианты приведены как собрано.")
    else:
        rec = analysis.get("recommend_index")
        reason = _clean(str(analysis.get("reason", "")), 400)
        cautions = _clean(str(analysis.get("cautions", "")), 400)
        if isinstance(rec, int) and 1 <= rec <= len(variants):
            lines.append(f"🥇 РЕКОМЕНДАЦИЯ: №{rec} — {variants[rec - 1].title}")
        elif rec is not None:
            lines.append(f"🥇 РЕКОМЕНДАЦИЯ: {rec}")
        if reason:
            lines.append(f"   Почему: {reason}")
        if cautions:
            lines.append(f"   ⚠️ Проверить перед покупкой: {cautions}")
        lines.append("")

    if errors:
        lines.append("⚠️ Проблемы при сборе данных:")
        lines.extend(f"   - {e}" for e in errors)
        lines.append("")

    lines.append(
        "Примечание: цены, рейтинги и наличие — на момент сбора; сверьте с карточкой товара. "
        "Чтобы добавить товар в корзину — вызовите shop_add_to_cart."
    )
    return "\n".join(lines).strip()
