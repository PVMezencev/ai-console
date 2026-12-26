"""youtrack_tools — инструменты для работы с проектами YouTrack.

Чтение (список задач, детали, комментарии, колонки) идёт через MCP-сервер
@antikirra/youtrack-mcp. Запись (добавление комментария, смена статуса) —
через REST API, т.к. MCP-сервер явно read-only.
"""

from youtrack_tools.config import ensure_youtrack_config, get_youtrack_config
from youtrack_tools.issues import (
    IssueNotFoundError,
    BoardResolutionError,
    UnknownColumnError,
    StateNotFoundError,
    list_my_tasks,
    list_project_issues,
    get_issue,
    get_issue_comments,
    get_board_columns,
    add_issue_comment,
    move_issue_to_column,
)

__all__ = [
    "ensure_youtrack_config",
    "get_youtrack_config",
    "IssueNotFoundError",
    "BoardResolutionError",
    "UnknownColumnError",
    "StateNotFoundError",
    "list_my_tasks",
    "list_project_issues",
    "get_issue",
    "get_issue_comments",
    "get_board_columns",
    "add_issue_comment",
    "move_issue_to_column",
]
