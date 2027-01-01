"""Асинхронные функции над kurigram (без UI).

Все функции принимают TelegramConfig и возвращают dict с данными или ошибкой,
никогда не бросают исключения наружу.

Клиент создаётся на каждый вызов — сюда же привязаны connect/disconnect;
для асинхронного импорта важно, что мы не вызываем ``start()`` (он запрашивает
интерактивный вход), а поднимаем соединение сами через ``connect()``.
"""

from __future__ import annotations

import asyncio

from pyrogram import Client
from pyrogram import errors as telegram_errors

from telegram_tools.config import TelegramConfig
from telegram_tools.messages import display_name, format_time_value, message_snippet

MAX_HISTORY_PER_CALL = 100  # предел на страницу (как у метода get_chat_history)


def _error_message(e: Exception) -> str:
    """Переводит ошибку kurigram/сеть в честное сообщение."""
    if isinstance(e, telegram_errors.FloodWait):
        seconds = getattr(e, "seconds", None)
        hint = f" Ожидается {seconds} с." if seconds else ""
        return f"❌ Telegram требует подождать{hint} повтора (троттлинг). Повторите позже."
    if isinstance(e, telegram_errors.FloodPremiumWait):
        seconds = getattr(e, "seconds", None)
        hint = f" Ожидается {seconds} с." if seconds else ""
        return f"❌ Telegram требует подождать{hint} — Premium-троттлинг. Повторите позже."
    if isinstance(e, telegram_errors.SessionPasswordNeeded):
        return "❌ Требуется пароль двухфакторной аутентификации — инструмент не вводит пароли."
    if isinstance(e, (telegram_errors.Unauthorized, telegram_errors.AuthKeyUnregistered)):
        return "❌ Сессия недействительна или истекла — перевыпустите TELEGRAM_SESSION."
    if isinstance(e, (telegram_errors.AuthKeyInvalid, telegram_errors.AuthKeyDuplicated,
                      telegram_errors.AuthTokenInvalid, telegram_errors.AuthTokenExpired)):
        return "❌ Сессия недействительна — перевыпустите TELEGRAM_SESSION."
    if isinstance(e, telegram_errors.PeerIdInvalid):
        return "❌ Диалог/пользователь не найден (неверный chat_id)."
    if isinstance(e, telegram_errors.ChannelPrivate):
        return "❌ Диалог приватный — у инструмента нет прав на чтение."
    if isinstance(e, telegram_errors.ChatWriteForbidden):
        return "❌ Нет прав на отправку сообщений в этот чат."
    if isinstance(e, telegram_errors.BadRequest):
        return f"❌ Неверная команда к Telegram: {e}"
    if isinstance(e, (TimeoutError, asyncio.TimeoutError)):
        return "❌ Telegram не ответил за отведённое время (таймаут)."
    return f"❌ Ошибка Telegram: {e}"


def _build_client(cfg: TelegramConfig) -> Client:
    return Client(
        "ai-console-telegram",
        api_id=cfg.api_id,
        api_hash=cfg.api_hash,
        session_string=cfg.session,
        no_updates=True,
        timeout=cfg.timeout,
        sleep_threshold=0,  # не ждём сами — инструменту честно отчитаться
        workers=1,
    )


def _dialog_from_raw(d) -> dict:
    chat = d.chat
    chat_type = chat.type.value if hasattr(chat.type, "value") else str(chat.type)
    username = getattr(chat, "username", None)
    # Chat.full_name = "first last" для приватных, title для групп/каналов
    title = chat.full_name or getattr(chat, "title", None) or (f"@{username}" if username else None)

    top_message = d.top_message
    last_text = ""
    last_date = ""
    top_id = None
    if top_message is not None:
        last_text = message_snippet(
            getattr(top_message, "text", None) or getattr(top_message, "caption", None),
            100,
        )
        last_date = format_time_value(getattr(top_message, "date", None))
        top_id = top_message.id

    return {
        "chat_id": chat.id,
        "chat_type": chat_type,
        "title": title,
        "username": username,
        "unread": d.unread_messages_count or 0,
        "unread_mentions": d.unread_mentions_count or 0,
        "top_message_id": top_id,
        "last_message_text": last_text,
        "last_message_date": last_date,
    }


def _message_from_raw(msg) -> dict:
    text = getattr(msg, "text", None)
    if text is None:
        text = getattr(msg, "caption", None)
    date = getattr(msg, "date", None)
    from_user = getattr(msg, "from_user", None)
    from_chat = getattr(msg, "sender_chat", None)
    has_media = any(
        getattr(msg, field, None) is not None
        for field in ("photo", "video", "audio", "voice", "document", "sticker", "animation", "video_note")
    )
    has_text = bool(str(text or "").strip())
    if not text and has_media:
        text = ""

    return {
        "id": msg.id,
        "date": format_time_value(date),
        "text": str(text).strip() if text else "",
        "outgoing": bool(getattr(msg, "outgoing", None)),
        "from_user_id": getattr(from_user, "id", None),
        "from_user_name": (
            " ".join(p for p in (getattr(from_user, "first_name", "") or "", getattr(from_user, "last_name", "") or "") if p)
            if from_user
            else None
        ) or (from_chat.title if from_chat is not None else None),
        "has_media": has_media,
        "has_text": has_text,
    }


async def _connect_and_open(cfg: TelegramConfig):
    """Создать и подключить клиент. Возвращает клиент; иначе — исключение."""
    app = _build_client(cfg)
    try:
        is_authorized = await app.connect()
    except Exception:
        try:
            await app.disconnect()
        except Exception:
            pass
        raise
    if not is_authorized:
        try:
            await app.disconnect()
        except Exception:
            pass
        raise telegram_errors.Unauthorized(
            "session is not authorized",
            rpc_name="connect",
        )
    return app


async def list_dialogs(cfg: TelegramConfig, limit: int = 20) -> dict:
    """Список диалогов. Возвращает {"dialogs": [...]} или {"error": "..."}."""
    app = None
    try:
        app = await _connect_and_open(cfg)
        dialogs: list[dict] = []

        async def _collect():
            async for d in app.get_dialogs(limit=limit):
                dialogs.append(_dialog_from_raw(d))
                if len(dialogs) >= limit:
                    break
            return dialogs

        dialogs = await asyncio.wait_for(_collect(), timeout=cfg.timeout)
        return {"dialogs": dialogs}
    except Exception as e:
        return {"error": _error_message(e)}
    finally:
        if app is not None:
            try:
                await app.disconnect()
            except Exception:
                pass


async def read_messages(cfg: TelegramConfig, chat_id, count: int = 15) -> dict:
    """Последние сообщения диалога. Возвращает {"messages": [...]} или {"error": "..."}."""
    app = None
    try:
        app = await _connect_and_open(cfg)
        messages: list[dict] = []

        async def _collect():
            async for msg in app.get_chat_history(chat_id, limit=min(count, MAX_HISTORY_PER_CALL)):
                messages.append(_message_from_raw(msg))
                if len(messages) >= count:
                    break
            return messages

        messages = await asyncio.wait_for(_collect(), timeout=cfg.timeout)
        return {"messages": messages}
    except Exception as e:
        return {"error": _error_message(e)}
    finally:
        if app is not None:
            try:
                await app.disconnect()
            except Exception:
                pass


async def send_message(cfg: TelegramConfig, chat_id, text: str, reply_to: int | None = None) -> dict:
    """Отправка сообщения. Возвращает {"ok": True, "message_id": int} или {"error": ...}."""
    app = None
    try:
        app = await _connect_and_open(cfg)

        async def _send():
            return await app.send_message(chat_id, text, reply_to_message_id=reply_to)

        msg = await asyncio.wait_for(_send(), timeout=cfg.timeout)
        message_id = getattr(msg, "id", None) if msg is not None else None
        if message_id is None:
            return {"error": "❌ Ответ Telegram не содержит id отправленного сообщения."}
        return {"ok": True, "message_id": message_id}
    except Exception as e:
        return {"error": _error_message(e)}
    finally:
        if app is not None:
            try:
                await app.disconnect()
            except Exception:
                pass
