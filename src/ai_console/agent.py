from typing import TypedDict, Any, Annotated, Sequence
from langchain_core.messages import BaseMessage, SystemMessage, ToolMessage
from langgraph.graph import StateGraph, START, END, add_messages
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from langchain_core.tools import tool

from email_tools.fetch import read_unread_emails
from email_tools.reply import reply_to_email
from email_tools.new_message import send_email
from price_tools.tools import PRICE_TOOLS
from weather_tools.tools import WEATHER_TOOLS
from nextcloud_tools.tools import NEXTCLOUD_TOOLS
from system_tools.tools import SYSTEM_TOOLS
from youtrack_tools.tools import YOUTRACK_TOOLS
from web_tools.tools import WEB_TOOLS
from news_tools.tools import NEWS_TOOLS
from shop_tools.tools import SHOP_TOOLS
from max_tools.tools import MAX_TOOLS
from vk_tools.tools import VK_TOOLS
from telegram_tools.tools import TELEGRAM_TOOLS

from ai_console.llm import get_llm

STOP = "STOP"

SYSTEM_PROMPT = (
    "Ты — чат-ассистент. Если пользователь прощается (например, "
    "«до свидания», «на сегодня всё») или просит завершить работу / закрыть "
    "диалог, вызови инструмент stop_and_exit."
)

class AgentState(TypedDict):
    """Состояние агента, содержащее историю сообщений"""
    messages: Annotated[Sequence[BaseMessage], add_messages]

def chat(state: AgentState) -> dict:
    llm = get_llm()
    llm_with_tools = llm.bind_tools(tools)
    messages = [SystemMessage(content=SYSTEM_PROMPT)] + list(state["messages"])
    response = llm_with_tools.invoke(messages)
    return {"messages": [response]}

def _is_stop(state: AgentState) -> str:
    last = state["messages"][-1]
    if isinstance(last, ToolMessage) and last.content == STOP:
        return "end"
    return "continue"


def graph_chat_build() -> CompiledStateGraph[Any, Any, Any, Any]:
    builder = StateGraph(AgentState)
    builder.add_node("chat", chat)
    builder.add_node("tools", ToolNode(tools))

    builder.add_edge(START, "chat")
    builder.add_conditional_edges("chat", tools_condition)
    builder.add_conditional_edges(
        "tools", _is_stop, {"end": END, "continue": "chat"}
    )
    return builder.compile()


@tool
def stop_and_exit() -> str:
    """Завершить диалог.

    Используй этот инструмент, когда пользователь:
    - прощается (например, «до свидания», «на сегодня всё»);
    - просит завершить работу / закрыть диалог.
    """

    return STOP

tools = [stop_and_exit, read_unread_emails, reply_to_email, send_email, *SYSTEM_TOOLS, *YOUTRACK_TOOLS, *PRICE_TOOLS, *WEATHER_TOOLS, *NEXTCLOUD_TOOLS, *WEB_TOOLS, *NEWS_TOOLS, *SHOP_TOOLS, *MAX_TOOLS, *VK_TOOLS, *TELEGRAM_TOOLS]
