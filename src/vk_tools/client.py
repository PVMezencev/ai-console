"""Асинхронные функции над vkx (без UI).

Все функции принимают VkConfig и возвращают dict с данными или ошибкой,
никогда не бросают исключения наружу.

Клиент создаётся на каждый вызов (probe + привязка к владельцу — дешевле,
чем поддерживать живое соединение между вызовами инструментов).
"""

from __future__ import annotations

from vkx import VKClient
from vkx import (
    TokenSourceError,
    VKAuthError,
    VKCaptchaError,
    VKError,
    VKFloodError,
    VKHttpError,
    VKInvalidTokenError,
    VKPermissionError,
    VKRateLimitError,
    VKRequestError,
    VKServerError,
    VKTimeoutError,
    VKTransportError,
    VKValidationError,
)

from vk_tools.config import VkConfig
from vk_tools.messages import format_time_value, message_snippet, sender_name_from_profile


async def _get_client(cfg: VkConfig) -> VKClient:
    cookies = cfg.parse_cookies_payload()
    vk = VKClient(
        tokens=[cfg.token] if cfg.token else None,
        cookies=cookies,
        timeout=cfg.timeout,
        interval=0.0,
        batching=False,
        pagination=False,
    )
    return vk


def _error_message(e: Exception) -> str:
    """Переводит ошибку vkx/сеть в честное сообщение."""
    if isinstance(e, TokenSourceError):
        return f"❌ Не удалось прочитать cookies: {e}"
    if isinstance(e, VKInvalidTokenError):
        return "❌ VK-токен/cookies недействительны — обновите VK_TOKEN или cookies."
    if isinstance(e, VKAuthError):
        return "❌ VK отказал в авторизации — проверьте cookies/токен."
    if isinstance(e, VKCaptchaError):
        return "❌ VK потребовал капчу — это проверка, которую инструмент не обходит."
    if isinstance(e, VKPermissionError):
        return "❌ VK отказал в доступе: у источника нет прав на эту операцию."
    if isinstance(e, VKTimeoutError):
        return "❌ VK не ответил за отведённое время (таймаут)."
    if isinstance(e, VKHttpError):
        status = getattr(e, "status_code", None)
        prefix = f"HTTP-ошибка VK ({status or '?'})"
        return f"❌ {prefix}: {e}"
    if isinstance(e, VKTransportError):
        return "❌ Сетевая ошибка при обращении к VK (сеть/таймаут подключения)."
    if isinstance(e, VKRateLimitError):
        retry = e.retry_after
        hint = f" Ожидается {retry:.0f} с." if retry else ""
        return f"❌ VK ограничил частоту запросов (троттлинг).{hint} Повторите позже."
    if isinstance(e, VKFloodError):
        return "❌ VK ограничил темп запросов (flood control). Повторите позже."
    if isinstance(e, VKServerError):
        return "❌ Сбой на стороне VK. Повторите позже."
    if isinstance(e, VKValidationError):
        return "❌ Ответ VK не удалось разобрать (формат отличается от ожидаемого)."
    if isinstance(e, VKRequestError):
        return f"❌ Неверный запрос к VK: {e}"
    if isinstance(e, VKError):
        return f"❌ VK: {e}"
    return f"❌ Ошибка VK: {e}"


def _conv_from_item(item, profile_names: dict, group_names: dict) -> dict:
    conversation = item.conversation
    peer = conversation.peer
    ptype = peer.type.value if hasattr(peer.type, "value") else str(peer.type)
    peer_id = peer.id

    name = None
    if ptype == "user":
        name = profile_names.get(peer_id)
    elif ptype == "group":
        gid = -peer_id if isinstance(peer_id, int) and peer_id < 0 else peer_id
        name = group_names.get(gid)

    last_message = item.last_message
    last_message_id = None
    last_message_text = ""
    last_message_date = ""
    if last_message is not None:
        last_message_id = last_message.id
        last_message_text = message_snippet(last_message.text, 100)
        last_message_date = format_time_value(last_message.date)

    return {
        "peer_id": peer_id,
        "peer_type": ptype,
        "local_id": peer.local_id,
        "unread_count": conversation.unread_count or 0,
        "name": name,
        "last_message_id": last_message_id,
        "last_message_text": last_message_text,
        "last_message_date": last_message_date,
    }


async def list_conversations(cfg: VkConfig, limit: int = 20) -> dict:
    """Список диалогов с именами. Возвращает {"conversations": [...]} или {"error": "..."}."""
    vk = await _get_client(cfg)
    try:
        response = await vk.messages.get_conversations(
            count=limit,
            extended=True,
            fields=["first_name", "last_name"],
        )
        profile_names: dict[int, str] = {}
        for p in response.profiles or []:
            profile_names[p.id] = sender_name_from_profile(p) or f"Пользователь {p.id}"
        group_names: dict[int, str] = {}
        for g in response.groups or []:
            gname = (g.name or "").strip()
            if g.id is not None and gname:
                group_names[g.id] = gname

        conversations = [
            _conv_from_item(item, profile_names, group_names)
            for item in (response.items or [])
        ]
        return {"conversations": conversations, "me_id": vk.user_id}
    except Exception as e:
        return {"error": _error_message(e)}
    finally:
        try:
            await vk.aclose()
        except Exception:
            pass


async def read_messages(cfg: VkConfig, peer_id: int, count: int = 15) -> dict:
    """История сообщений диалога. Возвращает {"messages": [...], "sender_names": {...}}."""
    vk = await _get_client(cfg)
    try:
        response = await vk.messages.get_history(
            peer_id=peer_id,
            count=count,
            extended=True,
            fields=["first_name", "last_name"],
        )
        sender_names: dict[int, str] = {}
        for p in response.profiles or []:
            sender_names[p.id] = sender_name_from_profile(p) or f"Пользователь {p.id}"

        messages = []
        for msg in response.items or []:
            messages.append(
                {
                    "id": msg.id,
                    "conversation_message_id": msg.conversation_message_id,
                    "from_id": msg.from_id,
                    "text": msg.text,
                    "date": format_time_value(msg.date),
                    "out": bool(msg.out),
                    "peer_id": msg.peer_id,
                    "deleted": bool(msg.deleted) if msg.deleted is not None else None,
                    "important": bool(msg.important) if msg.important is not None else None,
                }
            )
        return {"messages": messages, "sender_names": sender_names, "me_id": vk.user_id}
    except Exception as e:
        return {"error": _error_message(e)}
    finally:
        try:
            await vk.aclose()
        except Exception:
            pass


async def send_message(
    cfg: VkConfig,
    peer_id: int,
    text: str,
    reply_to: int | None = None,
) -> dict:
    """Отправка сообщения. Возвращает {"ok": True, "message_id": int} или {"error": ...}."""
    vk = await _get_client(cfg)
    try:
        result = await vk.messages.send(
            peer_id=peer_id,
            message=text,
            reply_to=reply_to,
        )
        message_id = None
        cmid = None
        try:
            first = result[0][0]
            message_id = getattr(first, "message_id", None)
            cmid = getattr(first, "cmid", None)
        except (IndexError, TypeError):
            pass
        if message_id is None:
            return {"error": "❌ Ответ VK не содержит message_id — отправка не подтверждена."}
        return {"ok": True, "message_id": message_id, "cmid": cmid}
    except Exception as e:
        return {"error": _error_message(e)}
    finally:
        try:
            await vk.aclose()
        except Exception:
            pass
