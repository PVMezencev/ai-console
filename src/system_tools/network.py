"""Состояние сети (только Linux)."""

import socket

import psutil

from system_tools.formatting import human_bytes


def _hex_to_ip(hex_addr: str) -> str:
    """Преобразует hex-адрес из /proc/net/route в IPv4-строку."""
    try:
        raw = bytes.fromhex(hex_addr)
        return ".".join(str(b) for b in reversed(raw))
    except Exception:
        return "?"


def _default_route() -> str:
    """Возвращает строку с маршрутом по умолчанию или пустую строку."""
    try:
        with open("/proc/net/route") as f:
            lines = f.read().splitlines()[1:]
        for line in lines:
            fields = line.split()
            if len(fields) >= 6 and fields[1] == "00000000":
                gateway = _hex_to_ip(fields[2])
                device = fields[0]
                return f"  шлюз по умолчанию: {gateway} (интерфейс {device})"
    except Exception as exc:
        return f"  не удалось определить шлюз по умолчанию ({exc})"
    return "  маршрут по умолчанию не найден"


def _speed_str(speed_mbps: int) -> str:
    """speed_mbps в Mbps (как полагает psutil)."""
    if not speed_mbps:
        return ""
    if speed_mbps >= 1000:
        return f", {speed_mbps / 1000:.0f} Гбит/с"
    return f", {speed_mbps} Мбит/с"


def _interface_lines(name: str) -> list[str]:
    """Собирает строки сводки по одному интерфейсу."""
    lines = []
    try:
        stats = psutil.net_if_stats().get(name)
        if stats:
            state = "UP" if stats.isup else "DOWN"
            lines.append(
                f"  {name}: {state}{_speed_str(stats.speed)} (MTU {stats.mtu})"
                f" flags={stats.flags or ''}"
            )
        else:
            lines.append(f"  {name}: состояние неизвестно")
    except Exception:
        lines.append(f"  {name}: состояние неизвестно")

    # Адреса
    try:
        addrs = psutil.net_if_addrs().get(name, [])
        ipv4 = ", ".join(a.address for a in addrs if a.family == socket.AF_INET)
        ipv6 = ", ".join(a.address for a in addrs if a.family == socket.AF_INET6)
        if ipv4 or ipv6:
            lines.append(f"    адреса: {ipv4 or '—'}" + (f" · IPv6: {ipv6}" if ipv6 else ""))
    except Exception:
        pass

    # Счётчики трафика
    try:
        counters = psutil.net_io_counters(pernic=True).get(name)
        if counters:
            lines.append(
                f"    отправлено: {human_bytes(counters.bytes_sent)} "
                f"({counters.packets_sent} пакетов), "
                f"получено: {human_bytes(counters.bytes_recv)} "
                f"({counters.packets_recv} пакетов)"
            )
            if counters.dropout or counters.dropin or counters.errout or counters.errin:
                lines.append(
                    f"    ошибки: in={counters.errin} out={counters.errout} "
                    f"потеряно: in={counters.dropin} out={counters.dropout}"
                )
    except Exception:
        pass
    return lines


def get_network_status() -> str:
    """Возвращает человекочитаемую сводку состояния сети."""
    lines = ["Состояние сети:"]
    try:
        names = list(psutil.net_if_stats().keys())
    except Exception as exc:
        return f"Состояние сети: не удалось получить информацию ({exc})"

    for name in names:
        lines.extend(_interface_lines(name))
    lines.append(_default_route())
    return "\n".join(lines)
