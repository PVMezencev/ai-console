"""Асинхронные функции над python-max-client (без UI).

Все функции принимают MaxConfig и возвращают dict с данными или ошибкой,
никогда не бросают исключения наружу.
"""

from __future__ import annotations

from python_max_client import MaxClient
from python_max_client.functions.chats import get_chats, get_chat_messages
from python_max_client.functions.messages import send_message
from python_max_client.functions.users import resolve_users

from max_tools.config import MaxConfig
from max_tools.messages import collect_sender_ids, sender_names_from_response


async def _get_client(cfg: MaxConfig):
    """Подключение + токен-логин. Возвращает MaxClient или dict с ошибкой."""
    client = MaxClient()
    await client.connect()
    try:
        await client.login_by_token(cfg.token, cfg.device_id)
    except Exception as e:
        try:
            await client.disconnect()
        except Exception:
            pass
        return {"error": f"Авторизация с токеном не удалась: {e}"}
    return client


async def list_chats(cfg: MaxConfig) -> dict:
    """Возвращает {"chats": [...]} или {"error": "..."}."""
    client = await _get_client(cfg)
    if isinstance(client, dict):
        return client
    try:
        response = get_chats(client)
        chats = []
        if isinstance(response, dict) and "payload" in response:
            chats = response.get("payload", {}).get("chats", []) or []
        else:
            return {"error": "Не удалось получить список чатов (ответ без данных)"}
        return {"chats": chats}
    except Exception as e:
        return {"error": str(e)}
    finally:
        try:
            await client.disconnect()
        except Exception:
            pass


async def read_chat(cfg: MaxConfig, chat_id, count: int) -> dict:
    """Возвращает {"chat_id": id, "messages": [...]} или {"error": "..."}."""
    client = await _get_client(cfg)
    if isinstance(client, dict):
        return client
    try:
        response = await get_chat_messages(client, chat_id, count=count)
        if not (isinstance(response, dict) and "payload" in response):
            return {"error": "Не удалось получить сообщения (ответ без данных)"}
        messages = response.get("payload", {}).get("messages", []) or []

        sender_ids = collect_sender_ids(messages)
        sender_names = {}
        if sender_ids:
            try:
                names_response = await resolve_users(client, sender_ids)
                sender_names = sender_names_from_response(names_response)
            except Exception:
                sender_names = {}

        return {"chat_id": chat_id, "messages": messages, "sender_names": sender_names}
    except Exception as e:
        return {"error": str(e)}
    finally:
        try:
            await client.disconnect()
        except Exception:
            pass


async def send_message_to_chat(cfg: MaxConfig, chat_id, text: str, reply_to=None) -> dict:
    """Возвращает {"ok": True} или {"error": "..."}."""
    client = await _get_client(cfg)
    if isinstance(client, dict):
        return client
    try:
        response = await send_message(client, chat_id, text, reply_to=reply_to)
        if isinstance(response, dict) and "error" in response.get("payload", {}):
            return {"error": response["payload"]["error"]}
        return {"ok": True}
    except Exception as e:
        return {"error": str(e)}
    finally:
        try:
            await client.disconnect()
        except Exception:
            pass
