import sys

from ai_console.config import ensure_imap_config
from email_tools.fetch import graph_email_read_build


def run_once():
    ensure_imap_config()
    graph = graph_email_read_build()
    result = graph.invoke({})
    if result.get("sent_ok"):
        print(f"Обработано писем: {len(result.get('processed_uids', []))}")
    else:
        print("Отправка не удалась — письма остались непрочитанными, "
              "будут обработаны при следующем запуске.", file=sys.stderr)
        sys.exit(1)


def main() -> None:
    run_once()


if __name__ == "__main__":
    main()