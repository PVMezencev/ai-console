import os
from typing import TypedDict, List, Any, Annotated, Sequence
from imap_tools import MailBox, AND
from langchain_core.messages import BaseMessage
from langgraph.graph import StateGraph, START, END, add_messages
from langgraph.graph.state import CompiledStateGraph
from langchain_core.tools import tool
from langgraph.prebuilt import ToolNode, tools_condition

from ai_console.llm import model_init


class AgentState(TypedDict):
    """Состояние агента, содержащее историю сообщений"""
    messages: Annotated[Sequence[BaseMessage], add_messages]

def chat(state: AgentState) -> dict:
    llm_host = os.getenv("LLM_HOST")
    llm_api_key = os.getenv("LLM_API_KEY")

    llm = model_init(llm_host, llm_api_key)
    llm_with_tools = llm.bind_tools(tools)
    response = llm_with_tools.invoke(state["messages"])
    return {"messages": [response]}

def graph_chat_build() -> CompiledStateGraph[Any, Any, Any, Any]:
    builder = StateGraph(AgentState)
    builder.add_node("chat", chat)
    builder.add_node("tools", ToolNode(tools))

    builder.add_edge(START, "chat")
    builder.add_conditional_edges("chat", tools_condition)
    builder.add_edge("tools", "chat")
    builder.add_edge("chat", END)
    return builder.compile()


class MailState(TypedDict):
    emails: List[dict]
    summaries: List[str]
    final_report: str
    sent_ok: bool
    processed_uids: List[str]  # UID успешно обработанных писем


def fetch_unread(state: MailState) -> dict:
    host = os.getenv("IMAP_HOST")
    port = int(os.getenv("IMAP_PORT", "993"))
    user = os.getenv("IMAP_USER")
    pwd = os.getenv("IMAP_PASSWORD")

    with MailBox(host, port).login(user, pwd, initial_folder="INBOX") as mb:
        mails = list(mb.fetch(AND(seen=False), headers_only=True, mark_seen=False))
        emails = []
        for m in mails:
            full = next(mb.fetch(AND(uid=m.uid), mark_seen=False), None)
            if full:
                emails.append({
                    "uid": full.uid,
                    "subject": full.subject or "(без темы)",
                    "sender": full.from_ or "(неизвестный отправитель)",
                    "date": str(full.date),
                    "body": (full.text or full.html or "")[:3000],
                })
    return {"emails": emails}


def summarize(state: MailState, ) -> dict:
    llm_host = os.getenv("LLM_HOST")
    llm_api_key = os.getenv("LLM_API_KEY")
    llm = model_init(llm_host, llm_api_key)
    summaries = []
    for e in state["emails"]:
        prompt = (
            "Кратко (2–3 предложения) перескажи суть письма. "
            "Выведи только сам пересказ:\n\n"
            f"Тема: {e['subject']}\n"
            f"Отправитель: {e['sender']}\n"
            f"Дата: {e['date']}\n\n"
            f"{e['body']}"
        )
        resp = llm.invoke(prompt)
        summaries.append(f"【{e['subject']}】{resp.content.strip()}")
    return {"summaries": summaries}


def format_report(state: MailState) -> dict:
    if not state["summaries"]:
        report = "Сегодня непрочитанных писем нет."
    else:
        report = f"Непрочитанные письма за сегодня ({len(state['summaries'])}):\n\n" + \
                 "\n\n".join(state["summaries"])
    return {"final_report": report}


def send_output(state: MailState) -> dict:
    """Отправка в Nextcloud, возврат флага успеха"""
    from ai_console.output import send_to_nextcloud
    try:
        send_to_nextcloud(state["final_report"])
        return {"sent_ok": True}
    except Exception:
        return {"sent_ok": False}


def mark_seen_node(state: MailState) -> dict:
    """Отмечать прочитанным только после успешной отправки"""
    if not state.get("sent_ok"):
        # Отправка не удалась, не отмечаем, письма будут получены снова при следующем запуске
        return {}

    uids = [e["uid"] for e in state["emails"]]
    if not uids:
        return {}

    host = os.getenv("IMAP_HOST")
    port = int(os.getenv("IMAP_PORT", "993"))
    user = os.getenv("IMAP_USER")
    pwd = os.getenv("IMAP_PASSWORD")

    with MailBox(host, port).login(user, pwd, initial_folder="INBOX") as mb:
        mb.flag(uids, ['\\Seen'], True)

    return {"processed_uids": uids}


def graph_email_read_build() -> CompiledStateGraph[Any, Any, Any, Any]:
    builder = StateGraph(MailState)
    builder.add_node("fetch", fetch_unread)
    builder.add_node("summarize", summarize)
    builder.add_node("format", format_report)
    builder.add_node("send", send_output)
    builder.add_node("mark_seen", mark_seen_node)

    builder.add_edge(START, "fetch")
    builder.add_edge("fetch", "summarize")
    builder.add_edge("summarize", "format")
    builder.add_edge("format", "send")
    builder.add_edge("send", "mark_seen")
    builder.add_edge("mark_seen", END)

    return builder.compile()


@tool
def read_unread_emails() -> str:
    """Прочитать непрочитанные письма, сделать сводку по каждому и отправить итоговый отчёт.

    Используй этот инструмент, когда пользователь просит:
    - прочитать / проверить почту
    - сделать сводку по непрочитанным письмам
    - отправить отчёт по почте
    Инструмент работает только с почтой. Не вызывай его, если пользователь
    не упоминает почту, письма, ящик, inbox или рассылку.
    """

    graph = graph_email_read_build()
    result = graph.invoke({})
    # result — это MailState после выполнения графа
    final_report = result.get("final_report", "")
    sent_ok = result.get("sent_ok", False)
    processed = result.get("processed_uids", [])

    return (
        f"Обработано писем: {len(processed)}\n"
        f"Отчёт отправлен: {'да' if sent_ok else 'нет'}\n\n"
        f"{final_report}"
    )


tools = [read_unread_emails]