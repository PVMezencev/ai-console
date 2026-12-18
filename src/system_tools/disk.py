"""Сводка по состоянию места на дисках (только Linux)."""

import psutil

from system_tools.formatting import human_bytes

# Псевдо-файловые системы и служебные loop-устройства (.snap и т.п.)
_SKIP_FSTYPES = {
    "squashfs",  # .snap-образы (/dev/loop*)
    "tmpfs",
    "devtmpfs",
    "proc",
    "sysfs",
    "cgroup",
    "cgroup2",
    "pstore",
    "debugfs",
}


def get_disk_usage() -> str:
    """Возвращает человекочитаемую сводку по всем реальным разделам."""
    lines = ["Состояние места на дисках:"]
    rows = []
    for part in psutil.disk_partitions(all=False):
        if part.fstype in _SKIP_FSTYPES:
            continue
        if "/loop" in part.device:
            continue
        try:
            usage = psutil.disk_usage(part.mountpoint)
        except Exception as exc:
            rows.append(f"  {part.device:24} {part.mountpoint:20} — недоступен ({exc})")
            continue
        if usage.total <= 0:
            continue
        rows.append(
            f"  {part.device:24} {part.mountpoint:20} ({part.fstype}): "
            f"занято {human_bytes(usage.used)} из {human_bytes(usage.total)} "
            f"({usage.percent:.1f}%), свободно {human_bytes(usage.free)}"
        )
    if not rows:
        return "Состояние места на дисках: разделы не найдены."
    lines.extend(rows)
    return "\n".join(lines)
