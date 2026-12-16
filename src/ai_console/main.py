from ai_console.config import ensure_imap_config
from ai_console.agent import graph

def run_once():
    ensure_imap_config()
    result = graph.invoke({})
    if result.get("sent_ok"):
        print(f"Обработано писем: {len(result.get('processed_uids', []))}")
    else:
        print("Отправка не удалась — письма остались непрочитанными, "
              "будут обработаны при следующем запуске.")

if __name__ == "__main__":
    run_once()