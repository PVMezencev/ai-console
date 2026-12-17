import os
from typing import TypedDict, Any, Annotated, Sequence
from langchain_core.messages import BaseMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, START, END, add_messages
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from email_tools.fetch import read_unread_emails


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


tools = [read_unread_emails]
