from ai_console.config import ensure_imap_config
from ai_console.agent import graph_chat_build, STOP
from langchain_core.messages import HumanMessage, ToolMessage

def main() -> None:
    ensure_imap_config()
    chat_history = []
    graph_chat = graph_chat_build()
    print('Начните общение:')
    while True:
        try:
            user_input = input('\nЯ:').strip()
            if not user_input:
                continue

            chat_history.append(HumanMessage(content=user_input))

            result = graph_chat.invoke({"messages": chat_history})

            if any(isinstance(m, ToolMessage) and m.content == STOP for m in result["messages"]):
                print('AI: До свидания!')
                break

            ai_message = result["messages"][-1]
            print(f"AI: {ai_message.content}")

            chat_history = result["messages"]

        except UnicodeDecodeError:
            print('я не смог прочесть введнные символы, попробуй еще раз =)')
            continue
        except KeyboardInterrupt:
            break
    print('Программа завершена')


if __name__ == "__main__":
    main()
