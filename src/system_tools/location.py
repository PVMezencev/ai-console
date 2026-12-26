"""Внешний IP и геолокация текущего местоположения.

Местоположение определяется по внешнему IP-адресу через сервисы геолокации —
это приблизительная оценка, а не GPS. Точные координаты устройства (GPS/GNSS)
по сети не определяются.
"""

import httpx

TIMEOUT = 10.0

# Источники внешнего IP — пробуем по очереди, чтобы учесть, что часть сервисов
# недоступна из некоторых сетей.
_EXTERNAL_IP_URLS = (
    "https://icanhazip.com",
    "https://ifconfig.me/ip",
    "https://checkip.amazonaws.com",
    "https://ip.sb/ip",
)

_GEO_URL = "https://ipinfo.io/json"


def _try_external_ip() -> tuple[str | None, str | None]:
    """Пробует сначала сервисы только-IP. Возвращает (ip, ошибка)."""
    last_error = None
    for url in _EXTERNAL_IP_URLS:
        try:
            resp = httpx.get(url, timeout=TIMEOUT, follow_redirects=True)
            resp.raise_for_status()
            ip = resp.text.strip()
            if ip:
                return ip, None
        except Exception as exc:
            last_error = f"{url} ({exc})"
    return None, last_error


def get_external_ip() -> str:
    """Возвращает строку с внешним IP этого устройства."""
    ip, error = _try_external_ip()
    if ip:
        return f"Внешний IP: {ip}"
    return f"Не удалось определить внешний IP (недоступны сервисы: {error})"


def _format_coords(loc: str) -> str | None:
    """loc вида 'lat,lon' → 'широты, долготы'. None — если не распарсить."""
    parts = loc.split(",")
    if len(parts) != 2:
        return None
    try:
        lat = float(parts[0])
        lon = float(parts[1])
    except ValueError:
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return f"{lat:.4f}, {lon:.4f}"


def get_current_location() -> str:
    """Возвращает строку с геолокацией текущего местоположения (по IP)."""
    verified_ip, _ = _try_external_ip()
    try:
        resp = httpx.get(_GEO_URL, timeout=TIMEOUT, follow_redirects=True)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        # Геолокация недоступна — честно возвращаем внешний IP без координат.
        if verified_ip:
            return (
                f"Внешний IP: {verified_ip}\n"
                f"Геолокация недоступна ({exc}). "
                "Координаты не определены."
            )
        return f"Не удалось определить местоположение и внешний IP ({exc})"

    geo_ip = (data.get("ip") or "").strip()
    loc = (data.get("loc") or "").strip()
    coords = _format_coords(loc) if loc else None

    # Надёжный внешний IP берём из сервисов только-IP; ipinfo.io бывает нестабилен,
    # поэтому его IP только перекрёстно сравниваем — и предупреждаем при расхождении.
    ip = verified_ip or geo_ip

    lines = ["Местоположение (по внешнему IP, приблизительно — не GPS):"]
    if ip:
        lines.append(f"  IP: {ip}")
    if verified_ip and geo_ip and verified_ip != geo_ip:
        lines.append(
            f"  предупреждение: сервис геолокации показывает другой IP ({geo_ip}); "
            "координаты могут соответствовать ему, а не проверенному адресу"
        )
    if coords:
        lines.append(f"  координаты: {coords}")
    else:
        lines.append("  координаты: недоступны")

    city = (data.get("city") or "").strip()
    region = (data.get("region") or "").strip()
    country = (data.get("country") or "").strip()
    location = ", ".join(p for p in (country, city, region) if p)
    if location:
        lines.append(f"  место: {location}")

    postal = (data.get("postal") or "").strip()
    if postal:
        lines.append(f"  индекс: {postal}")

    tz = (data.get("timezone") or "").strip()
    if tz:
        lines.append(f"  таймзона: {tz}")

    org = (data.get("org") or "").strip()
    if org:
        lines.append(f"  организация: {org}")

    hostname = (data.get("hostname") or "").strip()
    if hostname:
        lines.append(f"  хост: {hostname}")

    if coords:
        # Карта с маркером на месте (широту и долготу берём из loc)
        try:
            lat, lon = loc.split(",")
            lines.append(
                f"  карта: https://www.openstreetmap.org/?mlat={lat}&mlon={lon}"
                f"#map=12/{lat}/{lon}"
            )
        except Exception:
            pass

    lines.append(
        "  Примечание: координаты — приблизительная оценка по IP, "
        "а не GPS-позиция устройства."
    )
    return "\n".join(lines)
