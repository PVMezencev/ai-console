"""Общий хелпер для создания LLM-клиента из .env.

Поддерживает два вида авторизации:
- Bearer (по умолчанию): Authorization: Bearer <LLM_API_KEY>;
- HTTP Basic: если LLM_AUTH=basic или LLM_API_KEY написан как "login:password",
  клиент шлёт Authorization: Basic <base64("login:password")> (для серверов,
  требующих basic auth, например llm.uchi.red).
"""

import base64
import os

from langchain_openai import ChatOpenAI


def _basic_auth_header(api_key: str) -> str | None:
    if ":" not in api_key:
        return None
    return "Basic " + base64.b64encode(api_key.encode("utf-8")).decode("ascii")


def get_llm() -> ChatOpenAI:
    base_url = os.getenv("LLM_HOST")
    api_key = os.getenv("LLM_API_KEY")
    auth = (os.getenv("LLM_AUTH") or "").strip().lower()
    if auth == "basic" or (auth == "" and ":" in (api_key or "")):
        header = _basic_auth_header(api_key or "")
        if header:
            return ChatOpenAI(
                base_url=base_url,
                api_key=api_key,
                default_headers={"Authorization": header},
            )
    return ChatOpenAI(
        base_url=base_url,
        api_key=api_key,
    )
