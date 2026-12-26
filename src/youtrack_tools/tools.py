"""Инструменты для чат-агента (общая логика живёт в issues/config)."""

from langchain_core.tools import tool

from youtrack_tools.issues import (
    add_issue_comment as _add_issue_comment,
    get_issue as _get_issue,
    get_issue_comments as _get_issue_comments,
    list_my_tasks as _list_my_tasks,
    list_project_issues as _list_project_issues,
    move_issue_to_column as _move_issue_to_column,
)


@tool
def list_project_issues(project: str, limit: int = 10) -> str:
    """Список задач указанного проекта YouTrack.

    Используй этот инструмент, когда пользователь спрашивает:
    - какие задачи есть в проекте / список задач
    - что находится в работе / что открыто в <проекте>
    Инструмент работает только со списком задач одного проекта. Не вызывай его,
    если пользователь спрашивает о конкретной задаче, её комментариях или статусе.
    """
    return _list_project_issues(project, limit)


@tool
def list_my_tasks(statuses: str = "", limit: int = 10) -> str:
    """Список задач, поставленных на текущего пользователя YouTrack.

    По умолчанию — незавершённые. Если пользователь просит вывести задачи
    конкретного статуса или нескольких статусов, передайте их в statuses
    (через запятую или каждое в отдельности: 'In Progress', 'To Do').
    Статусы 'resolved'/'unresolved' работают как псевдо-значения.
    Параметры: statuses (необязательно — имена статусов через запятую),
    limit (макс. задач, по умолчанию 10).
    """
    return _list_my_tasks(statuses or None, limit)


@tool
def get_issue(issue_id: str) -> str:
    """Детали конкретной задачи: статус, автор, исполнитель, даты.

    Используй этот инструмент, когда пользователь спрашивает:
    - о конкретной задаче по её идентификатору (например, FOO-123)
    - что делает конкретная задача / её текущий статус
    Инструмент работает только с одной задачей. Не вызывай его, если нужны
    комментарии, список задач или история изменений.
    """
    return _get_issue(issue_id)


@tool
def get_issue_comments(issue_id: str) -> str:
    """Комментарии к конкретной задаче YouTrack (старые первой).

    Используй этот инструмент, когда пользователь спрашивает:
    - какие комментарии оставлены в задаче
    - что обсуждается в комментариях к задаче
    Инструмент работает только с комментариями одной задачи. Не вызывай его,
    если нужны данные самой задачи или полный список задач.
    """
    return _get_issue_comments(issue_id)


@tool
def add_issue_comment(issue_id: str, text: str) -> str:
    """Добавляет комментарий к конкретной задаче YouTrack.

    Инструмент изменяет данные YouTrack — вызывай ТОЛЬКО тогда, когда пользователь
    явно просит добавить комментарий к задаче, и НЕ вызывай для чтения данных.
    Параметры: issue_id (идентификатор задачи, например FOO-123),
    text (текст комментария на русском или английском).
    """
    return _add_issue_comment(issue_id, text)


@tool
def move_issue_to_column(issue_id: str, column: str, board: str = "") -> str:
    """Переносит задачу в другую колонку доски (меняет статус).

    Инструмент изменяет данные YouTrack — вызывай ТОЛЬКО тогда, когда пользователь
    явно просит переместить задачу в другую колонку доски.
    Параметры: issue_id (идентификатор задачи, например FOO-123),
    column (название колонки доски, например 'В работе', либо id состояния, например '76-214'),
    board (необязательно — название или id доски, если проект содержит несколько).
    """
    return _move_issue_to_column(issue_id, column, board_ref=board or None)


YOUTRACK_TOOLS = [
    list_project_issues,
    list_my_tasks,
    get_issue,
    get_issue_comments,
    add_issue_comment,
    move_issue_to_column,
]
