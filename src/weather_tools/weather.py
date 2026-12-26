"""Погода: Open-Meteo (атмосферная) + wttr.in (перекрёстная проверка) + xras.ru (космическая).

Open-Meteo — главный источник (бесплатный API, без ключа): геокодинг города
и прогноз с данными текущего времени и дневными. wttr.in — независимая
перекрёстная проверка текущих условий. xras.ru — космическая погода
(солнечная активность, магнитные бури, солнечный ветер, пятна).

xras.ru не имеет официального API: парсится HTML главной страницы. При
недоступности сайта её раздел просто помечается как недоступный —
атмосферная погода при этом продолжает работать.
"""

from __future__ import annotations

import re

import httpx

TIMEOUT = 15.0

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
WTTR_URL = "https://wttr.in"
XRAS_URL = "https://xras.ru/"

# Коды WMO (Open-Meteo) → описание на русском
WMO_CODES = {
    0: "ясно",
    1: "преимущественно ясно",
    2: "частично облачно",
    3: "пасмурно",
    45: "туман",
    48: "изморозь, туман",
    51: "лёгкая морось",
    53: "морось",
    55: "сильная морось",
    56: "замерзающая морось, лёгкая",
    57: "замерзающая морось, сильная",
    61: "небольшой дождь",
    63: "умеренный дождь",
    65: "сильный дождь",
    66: "замерзающий дождь, лёгкий",
    67: "замерзающий дождь, сильный",
    71: "небольшой снег",
    73: "умеренный снег",
    75: "сильный снег",
    77: "снежные зёрна",
    80: "небольшой ливень",
    81: "умеренный ливень",
    82: "сильный ливень",
    85: "небольшой снегопад",
    86: "сильный снегопад",
    95: "гроза",
    96: "гроза с градом, лёгкая",
    99: "гроза с градом, сильная",
}


def _get_json(url: str, **kwargs):
    with httpx.Client(timeout=TIMEOUT, follow_redirects=True) as client:
        resp = client.get(url, **kwargs)
        resp.raise_for_status()
        return resp.json()


# --------------------------------------------------------------------------- #
# Open-Meteo
# --------------------------------------------------------------------------- #
def geocode_city(city: str) -> dict | None:
    """Определяет координаты города через геокодинг Open-Meteo."""
    data = _get_json(
        GEOCODING_URL,
        params={"name": city, "count": 1, "language": "ru", "format": "json"},
    )
    results = data.get("results") or []
    if not results:
        return None
    r = results[0]
    return {
        "name": r.get("name") or city,
        "country": r.get("country"),
        "admin1": r.get("admin1"),
        "latitude": r.get("latitude"),
        "longitude": r.get("longitude"),
        "elevation": r.get("elevation"),
        "timezone": r.get("timezone"),
        "population": r.get("population"),
    }


def openmeteo_weather(lat: float, lon: float, days: int = 3) -> dict | None:
    """Текущая погода и дневной прогноз через Open-Meteo."""
    data = _get_json(
        FORECAST_URL,
        params={
            "latitude": lat,
            "longitude": lon,
            "current": (
                "temperature_2m,relative_humidity_2m,apparent_temperature,"
                "precipitation,weather_code,wind_speed_10m,wind_direction_10m,"
                "surface_pressure"
            ),
            "daily": (
                "weather_code,temperature_2m_max,temperature_2m_min,"
                "precipitation_probability_max,precipitation_sum"
            ),
            "forecast_days": days,
            "timezone": "auto",
        },
    )
    cur = data.get("current") or {}
    daily = data.get("daily") or {}

    def _daily_days():
        days_list = []
        times = daily.get("time") or []
        codes = daily.get("weather_code") or []
        maxs = daily.get("temperature_2m_max") or []
        mins = daily.get("temperature_2m_min") or []
        precips = daily.get("precipitation_probability_max") or []
        sums = daily.get("precipitation_sum") or []
        for i, t in enumerate(times):
            days_list.append({
                "date": t,
                "weather_code": codes[i] if i < len(codes) else None,
                "max_temp": maxs[i] if i < len(maxs) else None,
                "min_temp": mins[i] if i < len(mins) else None,
                "precip_prob": precips[i] if i < len(precips) else None,
                "precip_sum": sums[i] if i < len(sums) else None,
            })
        return days_list

    return {
        "timezone": data.get("timezone"),
        "elevation": data.get("elevation"),
        "current": {
            "time": cur.get("time"),
            "temperature": cur.get("temperature_2m"),
            "feels_like": cur.get("apparent_temperature"),
            "humidity": cur.get("relative_humidity_2m"),
            "precipitation": cur.get("precipitation"),
            "weather_code": cur.get("weather_code"),
            "wind_speed": cur.get("wind_speed_10m"),
            "wind_direction": cur.get("wind_direction_10m"),
            "pressure": cur.get("surface_pressure"),
        },
        "daily": _daily_days(),
    }


# --------------------------------------------------------------------------- #
# wttr.in — независимая перекрёстная проверка
# --------------------------------------------------------------------------- #
def wttr_weather(city: str, days: int = 3) -> dict | None:
    """Данные через wttr.in: текущие условия и дневные минимумы/максимумы."""
    data = _get_json(
        f"{WTTR_URL}/{city}",
        params={"format": "j1"},
        headers={"User-Agent": "ai-console"},
    )
    current = (data.get("current_condition") or [{}])[0]
    daily = data.get("weather") or []
    nearest = (data.get("nearest_area") or [{}])[0]

    day_lines = []
    for d in daily[:days]:
        day_lines.append({
            "date": d.get("date"),
            "max_temp": _to_float(d.get("maxtempC")),
            "min_temp": _to_float(d.get("mintempC")),
        })

    return {
        "location": nearest.get("areaName", [{}])[0].get("value") or city,
        "country": nearest.get("country", [{}])[0].get("value"),
        "current": {
            "temperature": _to_float(current.get("temp_C")),
            "feels_like": _to_float(current.get("FeelsLikeC")),
            "humidity": _to_float(current.get("humidity")),
            "wind_speed": _to_float(current.get("windspeedKmph")),
            "wind_dir": current.get("winddir16Point"),
            "visibility": _to_float(current.get("visibility")),
            "pressure": _to_float(current.get("pressure")),
            "uv": _to_float(current.get("uvIndex")),
            "precip": _to_float(current.get("precipMM")),
            "description": (current.get("weatherDesc") or [{}])[0].get("value"),
            "time": current.get("observation_time"),
        },
        "daily": day_lines,
    }


def _to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


# --------------------------------------------------------------------------- #
# xras.ru — космическая погода (парсинг HTML, официального API нет)
# --------------------------------------------------------------------------- #
def _xras_text(html: str) -> str:
    html = re.sub(r"<script.*?</script>", " ", html, flags=re.S | re.I)
    html = re.sub(r"<style.*?</style>", " ", html, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", html)
    text = (
        text.replace("&nbsp;", " ")
        .replace("&mdash;", "—")
        .replace("&ndash;", "–")
        .replace("&#160;", " ")
        .replace("&amp;", "&")
    )
    return re.sub(r"\s+", " ", text).strip()


def space_weather() -> dict | None:
    """Космическая погода с xras.ru (без официального API — парсим HTML)."""
    with httpx.Client(timeout=TIMEOUT, follow_redirects=True) as client:
        resp = client.get(XRAS_URL)
        resp.raise_for_status()
        html = resp.text

    blob = _xras_text(html)

    def _block(start_pat: str, end_pat: str = "") -> str:
        end = end_pat if end_pat else "$"
        m = re.search(f"{start_pat}(.*?){end}", blob, flags=re.S)
        return m.group(1).strip() if m else ""

    result: dict = {}

    m = re.search(r"Метео\s+индекс\s+([\d.]+)", blob)
    result["meteo_index"] = m.group(1) if m else None

    # Солнечные вспышки
    flares_block = _block("Солнечные вспышки", "последние вспышки")
    m = re.search(r"(\d+)\s+вспышки\s+за\s+24\s+часа", flares_block)
    result["flares_24h"] = m.group(1) if m else None
    m = re.search(
        r"C\s*[—-]\s*([\d]+)\s*\|?\s*M\s*[—-]\s*([\d]+)\s*\|?\s*X\s*[—-]\s*([\d]+)",
        flares_block,
    )
    if m:
        result["flares_breakdown"] = {"C": m.group(1), "M": m.group(2), "X": m.group(3)}
    # статус — первая фраза внутри блока, до вспышек-статистики
    m = re.match(r"([^\n]{3,60}?)(?:\d+\s+вспышки|за\s+24)", flares_block)
    result["flares_status"] = m.group(1).strip(" .,|—-") if m else None

    # Магнитные бури
    storms_block = _block("Магнитные бури", "Полярные сияния")
    m = re.search(r"Макс\.\s*Kp\s*([\d.]+)\s*за\s*24\s*ч", storms_block)
    result["max_kp_24h"] = m.group(1) if m else None
    m = re.search(r"индекс\s+([\d.]+)", storms_block)
    result["storm_index"] = m.group(1) if m else None
    m = re.search(r"(Спокойная обстановка|Умеренные\s+возмущения|Магнитная\s+буря)", storms_block)
    result["storms_status"] = m.group(0) if m else None

    # Полярные сияния
    aurora_block = _block("Полярные сияния", "Солнце")
    aurora_locs = re.findall(r"Россия|Европа|Северная Америка", aurora_block)
    result["aurora_regions"] = ", ".join(dict.fromkeys(aurora_locs)) if aurora_locs else None

    # Солнечный ветер
    wind_block = _block("Солнечный ветер", "Пятна")
    m = re.search(r"([\d.]+)\s*км/с", wind_block)
    result["wind_speed"] = m.group(0) if m else None
    m = re.search(r"температура\s+([\d.]+)k\s*K", wind_block)
    result["wind_temperature"] = f"{m.group(1)}k K" if m else None
    m = re.search(r"плотность\s+([\d.]+)\s*см", wind_block)
    result["wind_density"] = f"{m.group(1)} см-3" if m else None
    m = re.search(r"поле\s+B\s+t\s+([\d.]+)\s*нТл", wind_block)
    result["wind_field_bt"] = f"{m.group(1)} нТл" if m else None
    m = re.search(r"B\s+z\s+([+-]?[\d.]+)\s*нТл", wind_block)
    result["wind_field_bz"] = f"{m.group(1)} нТл" if m else None

    # Пятна
    spots_block = _block("Пятна", "Прогноз бурь")
    m = re.search(r"([\d]+)\s*областей", spots_block)
    result["sunspot_regions"] = m.group(1) if m else None

    # Прогноз бурь
    forecast_block = _block("Прогноз бурь", "")
    m = re.search(r"Kp\s*([\d.]+)", forecast_block)
    result["forecast_kp"] = m.group(1) if m else None
    m = re.search(r"вероятности\s+бурь,?\s*%?\s*((?:\d+\s*){3})", forecast_block)
    result["storm_probabilities"] = m.group(1).split() if m else None

    if not any(v for v in result.values()):
        return None
    return result


# --------------------------------------------------------------------------- #
# Форматирование отчёта
# --------------------------------------------------------------------------- #
def _fmt_num(value) -> str:
    if value is None:
        return "—"
    s = f"{value:.1f}".rstrip("0").rstrip(".")
    return s if s else "—"


def _fmt_temp(value) -> str:
    if not isinstance(value, (int, float)):
        return "—"
    return f"{_fmt_num(value)} °C"


def _fmt_wd(value) -> str:
    if not isinstance(value, (int, float)):
        return "—"
    return f"{_fmt_num(value)} км/ч"


def _weather_desc(code) -> str:
    if code is None:
        return "—"
    try:
        return WMO_CODES.get(int(code), f"код {code}")
    except (TypeError, ValueError):
        return "—"


_COMPASS = ("N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW")


def _compass(deg) -> str:
    """Сторона света по азимуту ветра (куда дует не показывает — откуда дует)."""
    if deg is None:
        return "—"
    try:
        return _COMPASS[int((float(deg) + 11.25) // 22.5) % 16]
    except (TypeError, ValueError):
        return "—"


def weather_report(city: str, days: int = 3) -> str:
    """Отчёт о погоде: Open-Meteo (основной), wttr.in (перекрёстка), xras.ru (космос)."""
    lines: list[str] = []
    errors: list[str] = []

    # 1. Геокодинг
    location = None
    try:
        location = geocode_city(city)
    except Exception as exc:
        errors.append(f"геокодинг: {exc}")

    if location is None:
        return (
            f"Не удалось определить город «{city}».\n"
            + (f"Ошибки: {'; '.join(errors)}" if errors else "")
        )

    place_parts = [location.get("name"), location.get("admin1"), location.get("country")]
    place = ", ".join(dict.fromkeys(p for p in place_parts if p))
    lines.append(f"Погода в {place}:")
    lines.append(
        f"  {location['name']}, {location['country'] or ''}, "
        f"{location['latitude']:.2f}, {location['longitude']:.2f}"
        + (f" ({location['elevation']:.0f} м)" if location.get("elevation") is not None else "")
    )
    if location.get("timezone"):
        lines.append(f"  часовой пояс: {location['timezone']}")

    # 2. Open-Meteo — основной источник
    try:
        w = openmeteo_weather(
            location["latitude"], location["longitude"], days=days
        )
        cur = w.get("current") or {}
        lines.append("")
        lines.append("Сейчас (Open-Meteo):")
        lines.append(
            f"  {_fmt_wd(cur.get('wind_speed'))} ({_compass(cur.get('wind_direction'))}), "
            f"температура {_fmt_temp(cur.get('temperature'))} "
            f"(ощущается {_fmt_temp(cur.get('feels_like'))}), "
            f"{_weather_desc(cur.get('weather_code'))}"
        )
        precip = cur.get("precipitation")
        precip_str = f"{precip:.1f} мм" if isinstance(precip, (int, float)) else "—"
        # wttr.in daily min/max — with same numeric formatting

        humidity = cur.get("humidity")
        pressure = cur.get("pressure")
        lines.append(
            f"  влажность {_fmt_num(humidity)}%, "
            f"осадки {precip_str}, "
            f"давление {pressure if pressure is not None else '—'} гПа"
        )
        lines.append(f"  время: {cur.get('time') or '—'}")
        if w.get("daily"):
            lines.append("")
            lines.append("Прогноз:")
            for d in w["daily"]:
                prob = f", осадки {d['precip_prob']:.0f}%" if d.get("precip_prob") is not None else ""
                sum_ = f", ∑ {d['precip_sum']:.1f} мм" if d.get("precip_sum") is not None else ""
                lines.append(
                    f"  {d['date']}: {_weather_desc(d.get('weather_code'))}, "
                    f"{_fmt_temp(d.get('min_temp'))}…{_fmt_temp(d.get('max_temp'))}{prob}{sum_}"
                )
    except Exception as exc:
        errors.append(f"Open-Meteo: {exc}")
        lines.append(f"\nСейчас (Open-Meteo): недоступно ({exc})")

    # 3. wttr.in — перекрёстная проверка
    try:
        wttr = wttr_weather(city, days=days)
        cur = wttr.get("current") or {}
        lines.append("")
        lines.append("wttr.in (перекрёстная проверка):")
        lines.append(
            f"  {_fmt_temp(cur.get('temperature'))} (ощущается {_fmt_temp(cur.get('feels_like'))}), "
            f"{cur.get('description') or '—'}"
        )
        lines.append(
            f"  влажность {_fmt_num(cur.get('humidity'))}%, "
            f"ветер {_fmt_wd(cur.get('wind_speed'))} {cur.get('wind_dir') or ''}, "
            f"видимость {_fmt_num(cur.get('visibility'))} км, "
            f"давление {_fmt_num(cur.get('pressure'))} гПа"
        )
        if wttr.get("daily"):
            for d in wttr["daily"]:
                lines.append(
                    f"  {d['date']}: {_fmt_temp(d.get('min_temp'))}…{_fmt_temp(d.get('max_temp'))}"
                )
    except Exception as exc:
        errors.append(f"wttr.in: {exc}")
        lines.append(f"\nwttr.in: недоступно ({exc})")

    # 4. Космическая погода — xras.ru
    try:
        sp = space_weather()
        if sp:
            lines.append("")
            lines.append("Космическая погода (xras.ru):")
            if sp.get("meteo_index"):
                lines.append(f"  метео-индекс: {sp['meteo_index']}")
            if sp.get("flares_status") or sp.get("flares_24h"):
                fb = ""
                if sp.get("flares_breakdown"):
                    fb = (f" (C — {sp['flares_breakdown']['C']}, "
                          f"M — {sp['flares_breakdown']['M']}, "
                          f"X — {sp['flares_breakdown']['X']})")
                status = sp.get("flares_status") or ""
                lines.append(
                    f"  вспышки за 24 ч: {sp.get('flares_24h') or '?'}{fb}"
                    + (f" — {status}" if status else "")
                )
            if sp.get("storms_status") or sp.get("max_kp_24h"):
                lines.append(
                    "  магнитные бури: "
                    + (sp.get("storms_status") or "—")
                    + (f", макс. Kp {sp['max_kp_24h']} за 24 ч" if sp.get("max_kp_24h") else "")
                )
            if sp.get("wind_speed"):
                lines.append(f"  солнечный ветер: {sp['wind_speed']}")
            if sp.get("wind_temperature") or sp.get("wind_density"):
                lines.append(
                    f"    температура {sp.get('wind_temperature') or '—'}, "
                    f"плотность {sp.get('wind_density') or '—'}"
                )
            if sp.get("wind_field_bt") or sp.get("wind_field_bz"):
                lines.append(
                    f"    поле: Bt {sp.get('wind_field_bt') or '—'}, "
                    f"Bz {sp.get('wind_field_bz') or '—'}"
                )
            if sp.get("sunspot_regions"):
                lines.append(f"  пятна: {sp['sunspot_regions']} областей")
            if sp.get("forecast_kp"):
                lines.append(f"  прогноз бурь: Kp {sp['forecast_kp']}")
            if sp.get("storm_probabilities"):
                probs = " / ".join(sp["storm_probabilities"])
                lines.append(f"    вероятности бурь, %: {probs}")
            if sp.get("aurora_regions"):
                lines.append(f"  полярные сияния: {sp['aurora_regions']}")
            if sp.get("storm_index"):
                lines.append(f"  индекс: {sp['storm_index']}")
        else:
            errors.append("xras.ru: не удалось разобрать страницу")
            lines.append("\nКосмическая погода (xras.ru): страница не содержит данных")
    except Exception as exc:
        errors.append(f"xras.ru: {exc}")
        lines.append(f"\nКосмическая погода (xras.ru): недоступно ({exc})")

    if errors:
        lines.append(f"\nПредупреждения: {'; '.join(errors)}")

    return "\n".join(lines)
