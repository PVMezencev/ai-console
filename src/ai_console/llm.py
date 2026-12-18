"""Общий хелпер для создания LLM-клиента из .env."""

import os

from langchain_openai import ChatOpenAI


def get_llm() -> ChatOpenAI:
    return ChatOpenAI(
        base_url=os.getenv("LLM_HOST"),
        api_key=os.getenv("LLM_API_KEY"),
    )
