import os
from typing import TypedDict, Any, Annotated, Sequence
from langchain_core.messages import BaseMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, START, END, add_messages
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from langchain_core.tools import tool

from email_tools.fetch import read_unread_emails
from price_tools.tools import PRICE_TOOLS
from weather_tools.tools import WEATHER_TOOLS
from nextcloud_tools.tools import NEXTCLOUD_TOOLS
from system_tools.tools import SYSTEM_TOOLS
from youtrack_tools.tools import YOUTRACK_TOOLS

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
    llm_host = os.getenv("LLM_HOST")
    llm_api_key = os.getenv("LLM_API_KEY")

    llm = ChatOpenAI(
        base_url=llm_host,
        api_key=llm_api_key,
    )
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

tools = [stop_and_exit, read_unread_emails, *SYSTEM_TOOLS, *YOUTRACK_TOOLS, *PRICE_TOOLS, *WEATHER_TOOLS, *NEXTCLOUD_TOOLS]
