"""Форматирование данных YouTrack в человекочитаемые строки."""

from datetime import datetime


def fmt_ts(ms) -> str:
    """Миллисекунды UTC → 'YYYY-MM-DD HH:MM' (местное время компьютера)."""
    if ms is None:
        return "—"
    try:
        return datetime.fromtimestamp(ms / 1000).strftime("%Y-%m-%d %H:%M")
    except (ValueError, OSError, OverflowError):
        return str(ms)


def fmt_comments(comments) -> str:
    """Оформляет список комментариев."""
    if not comments:
        return "Комментариев нет."
    parts = []
    for i, c in enumerate(comments, 1):
        author = c.get("author") or {}
        author_name = author.get("fullName") or author.get("login") or "?"
        text = (c.get("text") or "").strip()
        parts.append(f"[{i}] {author_name}, {fmt_ts(c.get('created'))}:\n{text}")
    return "\n\n".join(parts)


def fmt_issue(issue) -> str:
    """Оформляет данные задачи."""
    if not issue:
        return "Задачу не найдено."

    def field(name):
        for f in issue.get("customFields", []):
            if f.get("name") == name:
                return f.get("value")
        return None

    def value_name(v):
        if isinstance(v, dict):
            return v.get("localizedName") or v.get("name")
        return v

    state = value_name(field("State"))
    assignee = value_name(field("Assignee"))
    priority = value_name(field("Priority"))
    reporter = issue.get("reporter") or {}
    lines = [
        f"{issue.get('idReadable', '?')}: {issue.get('summary') or '(без темы)'}",
        f"Статус: {state or '—'}",
        f"Автор: {reporter.get('fullName') or reporter.get('login') or '—'}",
        f"Исполнитель: {assignee or '—'}",
    ]
    if priority:
        lines.append(f"Приоритет: {priority}")
    lines.append(f"Создана: {fmt_ts(issue.get('created'))}")
    lines.append(f"Обновлена: {fmt_ts(issue.get('updated'))}")
    if issue.get("resolved"):
        lines.append(f"Решена: {fmt_ts(issue.get('resolved'))}")
    return "\n".join(lines)


def fmt_issues_list(issues) -> str:
    """Оформляет список задач."""
    if not issues:
        return "В проекте нет задач."
    rows = []
    for i, issue in enumerate(issues):
        def field(name):
            for f in issue.get("customFields", []):
                if f.get("name") == name:
                    return f.get("value")
            return None

        def value_name(v):
            if isinstance(v, dict):
                return v.get("localizedName") or v.get("name")
            return v

        state = value_name(field("State"))
        assignee = value_name(field("Assignee"))
        lines = [
            f"{issue.get('idReadable', '?')}: {issue.get('summary') or '(без темы)'}",
            f"   статус: {state or '—'}, исполнитель: {assignee or '—'}",
        ]
        rows.append("\n".join(lines))
    return "\n\n".join(rows)


def _state_name(issue):
    for f in issue.get("customFields", []):
        if f.get("name") == "State":
            v = f.get("value")
            if isinstance(v, dict):
                return v.get("localizedName") or v.get("name") or ""
            return v or ""
    return ""


def fmt_my_tasks(issues, statuses=None) -> str:
    """Оформляет список задач текущего пользователя: номер, заголовок, статус."""
    if not issues:
        if statuses:
            return "Задач с указанными статусами нет."
        return "Нет незавершённых задач."
    header = (
        f"Мои незавершённые задачи ({len(issues)}):"
        if not statuses
        else f"Мои задачи ({len(issues)}):"
    )
    rows = []
    for issue in issues:
        rows.append(
            f"{issue.get('idReadable', '?')}: {issue.get('summary') or '(без темы)'}\n"
            f"   статус: {_state_name(issue) or '—'}"
        )
    return header + "\n\n" + "\n\n".join(rows)


def fmt_columns(columns) -> str:
    """Оформляет список колонок доски: [(presentation, state_name), ...]"""
    if not columns:
        return "Колонки доски не найдены."
    lines = ["Колонки доски:"]
    for presentation, state_name in columns:
        suffix = f" (состояние: {state_name})" if state_name else ""
        lines.append(f"  - {presentation}{suffix}")
    return "\n".join(lines)
