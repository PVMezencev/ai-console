"""Standalone CLI для системных инструментов."""

import argparse
import sys

from ai_console.config import ensure_llm_config
from system_tools.disk import get_disk_usage
from system_tools.network import get_network_status
from system_tools.summarize import summarize_report
from system_tools.system_info import get_system_overview


def run(section: str) -> str:
    if section == "all":
        parts = [get_system_overview(), get_disk_usage(), get_network_status()]
    elif section == "overview":
        parts = [get_system_overview()]
    elif section == "disk":
        parts = [get_disk_usage()]
    elif section == "network":
        parts = [get_network_status()]
    else:
        raise ValueError(f"unknown section: {section}")
    return "\n\n".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Вывести сводку о состоянии системы (Linux). "
                    "По умолчанию данные обрабатываются через нейросеть."
    )
    parser.add_argument(
        "section",
        nargs="?",
        default="all",
        choices=["all", "overview", "disk", "network"],
        help="что вывести (по умолчанию: all)",
    )
    parser.add_argument(
        "--raw",
        action="store_true",
        help="не обрабатывать данные через нейросеть — вывести сырой отчёт",
    )
    args = parser.parse_args()

    try:
        raw_report = run(args.section)
    except Exception as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        sys.exit(1)

    if args.raw:
        print(raw_report)
        return

    ensure_llm_config()
    try:
        print(summarize_report(raw_report))
    except Exception as exc:
        # Сырые данные важнее аккуратного оформления
        print(
            f"Предупреждение: не удалось обработать данные через нейросеть "
            f"({exc}). Вывод сырого отчёта.",
            file=sys.stderr,
        )
        print(raw_report)


if __name__ == "__main__":
    main()
