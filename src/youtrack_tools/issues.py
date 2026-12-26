"""Бизнес-логика работы с задачами YouTrack.

Чтение (список, детали, комментарии, доска) идёт через MCP-сервер
(npx -y @antikirra/youtrack-mcp). Запись (комментарий, смена статуса) —
через REST API, т.к. MCP-сервер явно read-only.
"""

import re

from youtrack_tools.config import get_youtrack_config
from youtrack_tools.mcp_client import get_mcp_client
from youtrack_tools.formatting import (
    fmt_comments,
    fmt_columns,
    fmt_issue,
    fmt_issues_list,
    fmt_my_tasks,
)
from youtrack_tools.rest import add_comment, set_issue_state


class IssuesError(RuntimeError):
    """Базовая ошибка работы с задачами."""


class IssueNotFoundError(IssuesError):
    pass


class BoardResolutionError(IssuesError):
    pass


class UnknownColumnError(IssuesError):
    pass


class StateNotFoundError(IssuesError):
    pass


_STATE_FIELD = "State"
_COLUMNS_PROJECTION = "columnSettings(columns(id,presentation,fieldValues(id,name,localizedName)))"
# поля детальной задачи — без description (он может содержать персональные данные)
_ISSUE_DETAIL_FIELDS = (
    "id,idReadable,summary,resolved,created,updated,"
    "reporter(id,login,fullName),updater(id,login,fullName),"
    "project(id,name,shortName),"
    "customFields(name,$type,value(id,name,localizedName,isResolved,login,fullName,text,presentation))"
)
_STATE_ID_RE = re.compile(r"^\d+-\d+$")


# ── helpers ─────────────────────────────────────────────────────────────────


def _state_of(issue):
    for f in issue.get("customFields", []) or []:
        if f.get("name") == _STATE_FIELD:
            return f.get("value") or {}
    return {}


def _value_name(v):
    if isinstance(v, dict):
        return v.get("localizedName") or v.get("name")
    return v


def _state_name(issue):
    state = _state_of(issue)
    return _value_name(state) or ""


def _normalize_statuses(statuses):
    """Нормализует список статусов: строка с запятыми или список, без пустых/дубликатов."""
    if isinstance(statuses, str):
        statuses = statuses.split(",")
    result = []
    for s in statuses or []:
        for part in str(s).split(","):
            part = part.strip()
            if not part:
                continue
            if part.lower() not in {r.lower() for r in result}:
                result.append(part)
    return result


def _status_match(issue, status):
    """Проверяет, подходит ли задача под фильтр статуса.

    Специальные псевдо-значения: 'resolved' / 'unresolved' (по метке resolved),
    остальное — сравнение с названием состояния (без учёта регистра).
    """
    key = status.lower()
    if key == "resolved":
        return issue.get("resolved") is not None
    if key == "unresolved":
        return issue.get("resolved") is None
    return _state_name(issue).lower() == key


def _find_issue_project_short_name(issue):
    project = issue.get("project") or {}
    return project.get("shortName") or project.get("name")


def _get_issue_or_raise(client, issue_id):
    issue = client.call("get_issue", {"issueId": issue_id, "fields": _ISSUE_DETAIL_FIELDS})
    if not isinstance(issue, dict) or not issue.get("id"):
        raise IssueNotFoundError(f"Задача {issue_id!r} не найдена.")
    return issue


def _resolve_board(client, project_short_name, board_ref=None):
    boards = client.call("get_agile_boards", {})
    if not isinstance(boards, list):
        raise BoardResolutionError("Не удалось получить список досок.")

    if board_ref:
        ref = board_ref.lower()
        for b in boards:
            if b.get("id") == board_ref or (b.get("name") or "").lower() == ref:
                return b
        raise BoardResolutionError(f"Доска {board_ref!r} не найдена.")

    matches = [
        b
        for b in boards
        if any(
            p.get("shortName") == project_short_name or p.get("id") == project_short_name
            for p in b.get("projects", []) or []
        )
    ]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        names = ", ".join(f"{b.get('name')!r} ({b.get('id')})" for b in matches)
        raise BoardResolutionError(
            f"Для проекта {project_short_name!r} найдено несколько досок: {names}. "
            "Укажите доску явно (--board)."
        )
    raise BoardResolutionError(f"Доска не найдена для проекта {project_short_name!r}.")


def _get_board_columns(client, board_id):
    board = client.call(
        "get_agile_board",
        {"agileId": board_id, "fields": _COLUMNS_PROJECTION},
    )
    columns = (board or {}).get("columnSettings", {}).get("columns", []) or []
    result = []
    for col in columns:
        presentation = col.get("presentation")
        field_values = col.get("fieldValues") or []
        state_name = field_values[0].get("name") if field_values and isinstance(field_values[0], dict) else None
        result.append((presentation, state_name))
    return result


def find_state_id(client, project_short_name, state_name):
    """Ищет состояние в проекте и возвращает его id (например '76-213').

    Сделано поиском по одной задаче в нужном состоянии — MCP read-only,
    поэтому приходится идти через read-запрос, чтобы узнать id состояния.
    """
    issues = client.call(
        "search_issues",
        {"query": f'project: {project_short_name} State: "{state_name}"', "limit": 1},
    )
    if isinstance(issues, list) and issues:
        state = _state_of(issues[0])
        if state.get("id"):
            return state["id"]
    raise StateNotFoundError(
        f"Не удалось определить id состояния {state_name!r} "
        f"(в проекте {project_short_name!r} нет задач в этом состоянии). "
        "Укажите id состояния явно (--state-id)."
    )


# ── public API ──────────────────────────────────────────────────────────────


def list_project_issues(project, limit=20):
    """Список задач указанного проекта (по умолчанию 20)."""
    if not project:
        raise IssuesError("Укажите проект, например helpdesk_dev.")
    client = get_mcp_client()
    issues = client.call(
        "search_issues",
        {"query": f"project: {project}", "limit": max(1, min(limit, 100))},
    )
    if not isinstance(issues, list):
        return fmt_issues_list([])
    return fmt_issues_list(issues)


def list_my_tasks(statuses=None, limit=20):
    """Задачи, поставленные на текущего пользователя.

    Без статусов — незавершённые задачи (серверный запрос 'assignee: me #Unresolved').
    С указанными статусами — задачи, чей статус попадает в список (сравнение по имени
    состояния, без учёта регистра; 'resolved'/'unresolved' — псевдо-статусы).
    """
    statuses = _normalize_statuses(statuses)
    limit = max(1, min(limit, 100))
    client = get_mcp_client()

    if not statuses:
        issues = client.call(
            "search_issues",
            {"query": "assignee: me #Unresolved", "limit": limit},
        )
        if not isinstance(issues, list):
            issues = []
        return fmt_my_tasks(issues)

    filtered = []
    skip = 0
    while len(filtered) < limit:
        batch = client.call(
            "search_issues",
            {"query": "assignee: me", "limit": 100, "skip": skip},
        )
        if not isinstance(batch, list) or not batch:
            break
        for issue in batch:
            if any(_status_match(issue, s) for s in statuses):
                filtered.append(issue)
                if len(filtered) >= limit:
                    break
        if len(batch) < 100:
            break
        skip += 100
    return fmt_my_tasks(filtered, statuses)


def get_issue(issue_id):
    """Данные конкретной задачи."""
    if not issue_id:
        raise IssuesError("Укажите идентификатор задачи, например FOO-123.")
    client = get_mcp_client()
    issue = _get_issue_or_raise(client, issue_id)
    return fmt_issue(issue)


def get_issue_comments(issue_id):
    """Комментарии к задаче."""
    if not issue_id:
        raise IssuesError("Укажите идентификатор задачи, например FOO-123.")
    client = get_mcp_client()
    _get_issue_or_raise(client, issue_id)
    comments = client.call("get_issue_comments", {"issueId": issue_id})
    if not isinstance(comments, list):
        return fmt_comments([])
    return fmt_comments(comments)


def get_board_columns(board_ref=None, project=None):
    """Колонки доски: список (название колонки, название состояния)."""
    client = get_mcp_client()
    if board_ref:
        board = _find_board_by_ref(client, board_ref)
    else:
        if not project:
            raise IssuesError("Укажите проект (или --board).")
        board = _resolve_board(client, project)
    columns = _get_board_columns(client, board.get("id"))
    return fmt_columns(columns)


def _find_board_by_ref(client, board_ref):
    boards = client.call("get_agile_boards", {})
    ref = board_ref.lower()
    for b in boards:
        if b.get("id") == board_ref or (b.get("name") or "").lower() == ref:
            return b
    raise BoardResolutionError(f"Доска {board_ref!r} не найдена.")


def add_issue_comment(issue_id, text):
    """Добавляет комментарий к задаче (REST API — MCP read-only)."""
    if not issue_id:
        raise IssuesError("Укажите идентификатор задачи, например FOO-123.")
    if not (text or "").strip():
        raise IssuesError("Текст комментария не может быть пустым.")
    client = get_mcp_client()
    _get_issue_or_raise(client, issue_id)
    base_url, token = get_youtrack_config()
    add_comment(issue_id, text, base_url=base_url, token=token)
    return f"Комментарий добавлен к задаче {issue_id}."


def move_issue_to_column(issue_id, column, board_ref=None, state_id=None):
    """Передвигает задачу в другую колонку доски (смена состояния, REST API).

    column — название колонки (например 'В работе') либо id состояния
    (например '76-214'). Если не передано состояние явно, id состояния
    определяется поиском по состоянию колонки в проекте.
    """
    if not issue_id:
        raise IssuesError("Укажите идентификатор задачи, например FOO-123.")
    if not (column or "").strip():
        raise IssuesError("Укажите колонку или id состояния.")

    client = get_mcp_client()
    issue = _get_issue_or_raise(client, issue_id)
    project = _find_issue_project_short_name(issue)
    board = _resolve_board(client, project, board_ref)

    column = column.strip()

    if _STATE_ID_RE.match(column):
        # передан готовый id состояния
        state_id = column
        target_presentation = None
    elif state_id is not None:
        # явно указанный id состояния — доверяем ему
        target_presentation = column
    else:
        columns = _get_board_columns(client, board["id"])
        target = None
        for presentation, state_name in columns:
            if presentation and presentation.lower() == column.lower():
                target = (presentation, state_name)
                break
        if target is None:
            for presentation, state_name in columns:
                if state_name and state_name.lower() == column.lower():
                    target = (presentation, state_name)
                    break
        if target is None:
            available = ", ".join(p for p, _ in columns if p)
            raise UnknownColumnError(
                f"Колонка {column!r} не найдена на доске {board.get('name')!r}. "
                f"Доступные колонки: {available}"
            )
        target_presentation, target_state_name = target
        if not target_state_name:
            raise StateNotFoundError(
                f"Не удалось определить состояние колонки {target_presentation!r}."
            )
        try:
            state_id = find_state_id(client, project, target_state_name)
        except StateNotFoundError:
            # запасной вариант — поиском по названию колонки
            state_id = find_state_id(client, project, target_presentation)

    base_url, token = get_youtrack_config()
    set_issue_state(issue_id, state_id, base_url=base_url, token=token)

    descr = target_presentation or column
    return (
        f"Задача {issue_id} перемещена в колонку {descr!r} (состояние {state_id})."
    )
