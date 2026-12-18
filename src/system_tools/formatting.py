"""Общие хелперы форматирования для отчётов системных инструментов."""

_UNITS = ("B", "KB", "MB", "GB", "TB", "PB")


def human_bytes(value: float) -> str:
    """Приводит объём в байтах к человекочитаемой строке (например, "1.2 GB")."""
    size = float(value)
    for unit in _UNITS:
        if abs(size) < 1024.0 or unit == _UNITS[-1]:
            if unit == "B":
                return f"{size:.0f} {unit}"
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} PB"


def human_seconds(seconds: float) -> str:
    """Приводит длительность в секундах к человекочитаемой строке."""
    seconds = int(seconds)
    if seconds < 0:
        seconds = 0
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, seconds = divmod(rem, 60)
    if days:
        return f"{days} дн. {hours} ч. {minutes} мин."
    if hours:
        return f"{hours} ч. {minutes} мин."
    if minutes:
        return f"{minutes} мин. {seconds} сек."
    return f"{seconds} сек."
