"""Standalone CLI для инструментов YouTrack."""

import argparse
import sys

from youtrack_tools.config import ensure_youtrack_config
from youtrack_tools.issues import (
    IssuesError,
    get_board_columns,
    get_issue,
    get_issue_comments,
    list_my_tasks,
    list_project_issues,
    add_issue_comment,
    move_issue_to_column,
)


def _print_error(exc) -> None:
    print(f"Ошибка: {exc}", file=sys.stderr)
    sys.exit(1)


def cmd_list(args) -> None:
    print(list_project_issues(args.project, limit=args.limit))


def cmd_my_tasks(args) -> None:
    print(list_my_tasks(args.status, args.limit))


def cmd_issue(args) -> None:
    print(get_issue(args.issue_id))


def cmd_comments(args) -> None:
    print(get_issue_comments(args.issue_id))


def cmd_columns(args) -> None:
    print(get_board_columns(board_ref=args.board, project=args.project))


def cmd_comment(args) -> None:
    print(add_issue_comment(args.issue_id, args.text))


def cmd_set_state(args) -> None:
    print(
        move_issue_to_column(
            args.issue_id,
            args.column,
            board_ref=args.board,
            state_id=args.state_id,
        )
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Инструменты YouTrack: задачи, комментарии, колонки доски.",
        epilog="Чтение идёт через MCP-сервер, запись — через REST API.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("list", help="список задач проекта")
    p.add_argument("project", help="код проекта или имя (например helpdesk_dev)")
    p.add_argument("--limit", type=int, default=20, help="макс. задач (по умолчанию: 20)")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("my-tasks", help="мои задачи (поставленные на меня)")
    p.add_argument(
        "--status",
        action="append",
        metavar="STATUS",
        help="фильтр по статусу (можно повторять или через запятую). "
        "По умолчанию выводятся незавершённые задачи",
    )
    p.add_argument("--limit", type=int, default=20, help="макс. задач (по умолчанию: 20)")
    p.set_defaults(func=cmd_my_tasks)

    p = sub.add_parser("issue", help="данные конкретной задачи")
    p.add_argument("issue_id", help="идентификатор задачи (например FOO-123)")
    p.set_defaults(func=cmd_issue)

    p = sub.add_parser("comments", help="комментарии к задаче")
    p.add_argument("issue_id", help="идентификатор задачи (например FOO-123)")
    p.set_defaults(func=cmd_comments)

    p = sub.add_parser("columns", help="колонки доски (для выбора целевой колонки)")
    p.add_argument("--board", help="id или название доски (если проекта с несколькими досками)")
    p.add_argument("--project", help="код проекта (если доска не указана)")
    p.set_defaults(func=cmd_columns)

    p = sub.add_parser("comment", help="добавить комментарий к задаче")
    p.add_argument("issue_id", help="идентификатор задачи")
    p.add_argument("--text", required=True, help="текст комментария")
    p.set_defaults(func=cmd_comment)

    p = sub.add_parser("set-state", help="переложить задачу в другую колонку доски")
    p.add_argument("issue_id", help="идентификатор задачи")
    p.add_argument(
        "column",
        help="название колонки (например 'В работе'), состояние или id состояния (например '76-214')",
    )
    p.add_argument("--board", help="id или название доски")
    p.add_argument("--state-id", help="явный id состояния (например '76-214')")
    p.set_defaults(func=cmd_set_state)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    ensure_youtrack_config()
    try:
        args.func(args)
    except IssuesError as exc:
        _print_error(exc)
    except Exception as exc:
        _print_error(exc)


if __name__ == "__main__":
    main()
