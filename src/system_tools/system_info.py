"""Общие сведения о системе (только Linux)."""

import os
import platform
import socket
import time

import psutil

from system_tools.formatting import human_bytes, human_seconds


def _os_pretty_name() -> str:
    """Пытается прочитать PRETTY_NAME из /etc/os-release."""
    try:
        with open("/etc/os-release") as f:
            for line in f:
                if line.startswith("PRETTY_NAME="):
                    return line.split("=", 1)[1].strip().strip('"')
    except Exception:
        pass
    return f"{platform.system()} {platform.release()}"


def get_system_overview() -> str:
    """Возвращает человекочитаемую сводку общих сведений о системе."""
    lines = ["Общие сведения о системе:"]

    try:
        host = socket.gethostname()
    except Exception:
        host = "?"
    lines.append(f"  хост: {host}")

    lines.append(f"  ОС: {_os_pretty_name()}")

    try:
        kernel = platform.release()
        machine = platform.machine()
        lines.append(f"  ядро: {kernel} ({machine})")
    except Exception:
        pass

    try:
        logical = psutil.cpu_count(logical=True)
        physical = psutil.cpu_count(logical=False)
        cpu_pct = psutil.cpu_percent(interval=0.2)
        if physical and physical != logical:
            lines.append(f"  CPU: {logical} потоков ({physical} физических ядер), загрузка {cpu_pct:.1f}%")
        else:
            lines.append(f"  CPU: {logical} потоков, загрузка {cpu_pct:.1f}%")
    except Exception:
        pass

    try:
        load1, load5, load15 = os.getloadavg()
        lines.append(f"  средняя загрузка (1/5/15 мин): {load1:.2f} / {load5:.2f} / {load15:.2f}")
    except Exception:
        pass

    try:
        mem = psutil.virtual_memory()
        lines.append(
            f"  память: занято {human_bytes(mem.used)} из {human_bytes(mem.total)} "
            f"({mem.percent:.1f}%), свободно {human_bytes(mem.available)}"
        )
    except Exception:
        pass

    try:
        swap = psutil.swap_memory()
        lines.append(
            f"  swap: занято {human_bytes(swap.used)} из {human_bytes(swap.total)} "
            f"({swap.percent:.1f}%)"
        )
    except Exception:
        pass

    try:
        boot = psutil.boot_time()
        uptime = time.time() - boot
        lines.append(f"  аптайм: {human_seconds(uptime)}")
        lines.append(f"  загружен: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(boot))}")
    except Exception:
        pass

    return "\n".join(lines)
