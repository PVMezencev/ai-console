"""Тесты для telegram_tools (без сети): чистая логика + mock-клиент."""

from datetime import datetime

import pytest

import telegram_tools.client as tg_client
import telegram_tools.tools as tg_tools_mod
from telegram_tools.config import NOT_CONFIGURED, get_telegram_config
from telegram_tools.messages import (
    chat_icon,
    display_name,
    format_message_line,
    format_time_value,
    message_snippet,
    resolve_chat,
)


# --- config ---

class TestGetTelegramConfig:
    def test_missing_everything_returns_none(self, monkeypatch):
        monkeypatch.delenv("TELEGRAM_API_ID", raising=False)
        monkeypatch.delenv("TELEGRAM_API_HASH", raising=False)
        monkeypatch.delenv("TELEGRAM_SESSION", raising=False)
        assert get_telegram_config() is None

    def test_missing_hash_returns_none(self, monkeypatch):
        monkeypatch.setenv("TELEGRAM_API_ID", "12345")
        monkeypatch.delenv("TELEGRAM_API_HASH", raising=False)
        monkeypatch.setenv("TELEGRAM_SESSION", "sess")
        assert get_telegram_config() is None

    def test_invalid_api_id_returns_none(self, monkeypatch):
        monkeypatch.setenv("TELEGRAM_API_ID", "не число")
        monkeypatch.setenv("TELEGRAM_API_HASH", "hash")
        monkeypatch.setenv("TELEGRAM_SESSION", "sess")
        assert get_telegram_config() is None

    def test_full_config(self, monkeypatch):
        monkeypatch.setenv("TELEGRAM_API_ID", "12345")
        monkeypatch.setenv("TELEGRAM_API_HASH", "hash")
        monkeypatch.setenv("TELEGRAM_SESSION", "sess")
        cfg = get_telegram_config()
        assert cfg.api_id == 12345
        assert cfg.api_hash == "hash"
        assert cfg.session == "sess"
        assert cfg.timeout == 30.0

    def test_timeout_parsed(self, monkeypatch):
        monkeypatch.setenv("TELEGRAM_API_ID", "12345")
        monkeypatch.setenv("TELEGRAM_API_HASH", "hash")
        monkeypatch.setenv("TELEGRAM_SESSION", "sess")
        monkeypatch.setenv("TELEGRAM_TIMEOUT", "12.5")
        assert get_telegram_config().timeout == 12.5

    def test_timeout_invalid_falls_back(self, monkeypatch):
        monkeypatch.setenv("TELEGRAM_API_ID", "12345")
        monkeypatch.setenv("TELEGRAM_API_HASH", "hash")
        monkeypatch.setenv("TELEGRAM_SESSION", "sess")
        monkeypatch.setenv("TELEGRAM_TIMEOUT", "не-число")
        assert get_telegram_config().timeout == 30.0


# --- messages: чистая логика ---

class TestMessages:
    def test_chat_icon(self):
        assert chat_icon("private") == "👤"
        assert chat_icon("bot") == "🤖"
        assert chat_icon("group") == "👥"
        assert chat_icon("supergroup") == "👥"
        assert chat_icon("channel") == "📢"
        assert chat_icon("unknown") == "💬"

    def test_display_name_title_and_username_and_fallback(self):
        assert display_name({"title": "Иван"}) == "Иван"
        assert display_name({"title": "", "username": "ivanov"}) == "@ivanov"
        assert display_name({"title": ""}) == "Диалог None"
        assert display_name({"title": "", "username": "", "chat_id": 5}) == "Диалог 5"

    def test_message_snippet_truncates(self):
        assert message_snippet("короткий") == "короткий"
        long_text = "слово " * 30
        assert len(message_snippet(long_text, 50)) == 50
        assert message_snippet("") == ""
        assert message_snippet(None) == ""
        assert message_snippet("a\nb\nc") == "a b c"

    def test_format_time_value(self):
        assert format_time_value(datetime(2025, 5, 14, 12, 30)) == "14.05 12:30"
        assert format_time_value("2025-05-14T12:30:00") == "14.05 12:30"
        assert format_time_value("") == ""
        assert format_time_value(None) == ""
        assert format_time_value("не-дата") == "не-дата"

    def test_resolve_chat_by_id(self):
        dialogs = [{"chat_id": 111, "title": "Иван"}, {"chat_id": 222, "title": "Анна"}]
        d, error = resolve_chat(dialogs, "222")
        assert error is None and d["chat_id"] == 222

    def test_resolve_chat_by_index(self):
        dialogs = [{"chat_id": 111, "title": "Иван"}, {"chat_id": 222, "title": "Анна"}]
        d, error = resolve_chat(dialogs, "2")
        assert error is None and d["chat_id"] == 222

    def test_resolve_chat_by_name_substring(self):
        dialogs = [{"chat_id": 111, "title": "Иван Петров"}, {"chat_id": 222, "title": "Анна Сидорова"}]
        d, error = resolve_chat(dialogs, "анна")
        assert error is None and d["chat_id"] == 222

    def test_resolve_chat_by_username(self):
        dialogs = [{"chat_id": 111, "title": "", "username": "ivanov"}]
        d, error = resolve_chat(dialogs, "@ivanov")
        assert error is None and d["chat_id"] == 111

    def test_resolve_chat_ambiguous(self):
        dialogs = [{"chat_id": 1, "title": "Иван-1"}, {"chat_id": 2, "title": "Иван-2"}]
        d, error = resolve_chat(dialogs, "ван")
        assert d is None
        assert "Кандидаты" in error and "Иван-1" in error

    def test_resolve_chat_not_found(self):
        d, error = resolve_chat([{"chat_id": 1, "title": "Иван"}], "Ольга")
        assert d is None and "не найден" in error

    def test_resolve_chat_empty_ref(self):
        d, error = resolve_chat([{"chat_id": 1}], "  ")
        assert d is None and error

    def test_format_message_line_outgoing(self):
        msg = {"text": "привет", "date": "14.05 12:30", "outgoing": True}
        assert "Вы: привет" in format_message_line(msg)

    def test_format_message_line_incoming(self):
        msg = {"text": "привет", "date": "14.05 12:30", "outgoing": False, "from_user_name": "Иван"}
        assert "Иван: привет" in format_message_line(msg)

    def test_format_message_line_media_only(self):
        msg = {"text": "", "date": "", "outgoing": False, "has_media": True}
        assert "[вложение]" in format_message_line(msg)

    def test_format_message_line_empty(self):
        assert format_message_line({"text": "", "date": ""}) == ""


# --- tools: sync-обёртки с mock'анными async-функциями ---

class TestTelegramListTool:
    def test_not_configured(self, monkeypatch):
        monkeypatch.delenv("TELEGRAM_API_ID", raising=False)
        monkeypatch.delenv("TELEGRAM_API_HASH", raising=False)
        monkeypatch.delenv("TELEGRAM_SESSION", raising=False)
        out = tg_tools_mod.telegram_list_dialogs.invoke({"limit": 20})
        assert "Telegram-аккаунт не настроен" in out

    def test_empty(self, monkeypatch):
        monkeypatch.setenv("TELEGRAM_API_ID", "1")
        monkeypatch.setenv("TELEGRAM_API_HASH", "h")
        monkeypatch.setenv("TELEGRAM_SESSION", "s")
        monkeypatch.setattr(tg_tools_mod, "_run", lambda coro: coro)
        monkeypatch.setattr(tg_tools_mod, "_async_list_dialogs",
                            lambda cfg, limit=20: {"dialogs": []})
        out = tg_tools_mod.telegram_list_dialogs.invoke({"limit": 20})
        assert "нет диалогов" in out

    def test_list_output(self, monkeypatch):
        monkeypatch.setenv("TELEGRAM_API_ID", "1")
        monkeypatch.setenv("TELEGRAM_API_HASH", "h")
        monkeypatch.setenv("TELEGRAM_SESSION", "s")
        monkeypatch.setattr(tg_tools_mod, "_run", lambda coro: coro)
        monkeypatch.setattr(tg_tools_mod, "_async_list_dialogs",
                            lambda cfg, limit=20: {"dialogs": [
                                {"chat_id": 111, "chat_type": "private", "title": "Иван",
                                 "unread": 3, "last_message_text": "привет", "last_message_date": "14.05 12:30"},
                                {"chat_id": 222, "chat_type": "channel", "title": "Новостник",
                                 "unread": 0, "last_message_text": "", "last_message_date": ""},
                            ]})
        out = tg_tools_mod.telegram_list_dialogs.invoke({"limit": 20})
        assert "Иван" in out
        assert "id 111" in out
        assert "Новостник" in out
        assert "непрочитано: 3" in out
        assert "привет" in out


class TestTelegramReadTool:
    def _setup(self, monkeypatch):
        monkeypatch.setenv("TELEGRAM_API_ID", "1")
        monkeypatch.setenv("TELEGRAM_API_HASH", "h")
        monkeypatch.setenv("TELEGRAM_SESSION", "s")
        monkeypatch.setattr(tg_tools_mod, "_run", lambda coro: coro)

    def test_not_configured(self, monkeypatch):
        monkeypatch.delenv("TELEGRAM_API_ID", raising=False)
        monkeypatch.delenv("TELEGRAM_API_HASH", raising=False)
        monkeypatch.delenv("TELEGRAM_SESSION", raising=False)
        out = tg_tools_mod.telegram_read_messages.invoke({"chat": "любой"})
        assert "Telegram-аккаунт не настроен" in out

    def test_not_found(self, monkeypatch):
        self._setup(monkeypatch)
        monkeypatch.setattr(tg_tools_mod, "_async_list_dialogs",
                            lambda cfg, limit=20: {"dialogs": []})
        out = tg_tools_mod.telegram_read_messages.invoke({"chat": "Нет"})
        assert "не найден" in out

    def test_success(self, monkeypatch):
        self._setup(monkeypatch)
        monkeypatch.setattr(tg_tools_mod, "_async_list_dialogs",
                            lambda cfg, limit=20: {"dialogs": [
                                {"chat_id": 111, "chat_type": "private", "title": "Иван"},
                            ]})
        monkeypatch.setattr(tg_tools_mod, "_async_read_messages",
                            lambda cfg, chat_id, count: {
                                "messages": [
                                    {"id": 1, "date": "14.05 12:30", "text": "привет", "outgoing": False,
                                     "from_user_id": 111, "from_user_name": "Иван"},
                                    {"id": 2, "date": "14.05 12:31", "text": "привет", "outgoing": True},
                                    {"id": 3, "date": "", "text": "", "outgoing": False, "has_media": True},
                                ],
                            })
        out = tg_tools_mod.telegram_read_messages.invoke({"chat": "Иван", "count": 15})
        assert "Иван" in out
        assert "Иван: привет" in out
        assert "Вы: привет" in out

    def test_read_error_reported(self, monkeypatch):
        self._setup(monkeypatch)
        monkeypatch.setattr(tg_tools_mod, "_async_list_dialogs",
                            lambda cfg, limit=20: {"dialogs": [
                                {"chat_id": 111, "chat_type": "private", "title": "Иван"},
                            ]})
        monkeypatch.setattr(tg_tools_mod, "_async_read_messages",
                            lambda cfg, chat_id, count: {"error": "обрыв"})
        out = tg_tools_mod.telegram_read_messages.invoke({"chat": "Иван"})
        assert "обрыв" in out


class TestTelegramSendTool:
    def _setup(self, monkeypatch):
        monkeypatch.setenv("TELEGRAM_API_ID", "1")
        monkeypatch.setenv("TELEGRAM_API_HASH", "h")
        monkeypatch.setenv("TELEGRAM_SESSION", "s")
        monkeypatch.setattr(tg_tools_mod, "_run", lambda coro: coro)

    def test_not_configured(self, monkeypatch):
        monkeypatch.delenv("TELEGRAM_API_ID", raising=False)
        monkeypatch.delenv("TELEGRAM_API_HASH", raising=False)
        monkeypatch.delenv("TELEGRAM_SESSION", raising=False)
        out = tg_tools_mod.telegram_send_message.invoke({"chat": "Иван", "text": "привет"})
        assert "Telegram-аккаунт не настроен" in out

    def test_empty_text_asks_clarification(self, monkeypatch):
        self._setup(monkeypatch)
        monkeypatch.setattr(tg_tools_mod, "_async_list_dialogs",
                            lambda cfg, limit=20: {"dialogs": [
                                {"chat_id": 111, "chat_type": "private", "title": "Иван"},
                            ]})
        out = tg_tools_mod.telegram_send_message.invoke({"chat": "Иван", "text": ""})
        assert "Какой текст отправить" in out
        assert "Иван" in out

    def test_not_found(self, monkeypatch):
        self._setup(monkeypatch)
        monkeypatch.setattr(tg_tools_mod, "_async_list_dialogs",
                            lambda cfg, limit=20: {"dialogs": []})
        out = tg_tools_mod.telegram_send_message.invoke({"chat": "Нет", "text": "привет"})
        assert "не найден" in out

    def test_successful_send(self, monkeypatch):
        self._setup(monkeypatch)
        calls = []
        monkeypatch.setattr(tg_tools_mod, "_async_list_dialogs",
                            lambda cfg, limit=20: {"dialogs": [
                                {"chat_id": 111, "chat_type": "private", "title": "Иван"},
                            ]})

        def fake_send(cfg, chat_id, text, reply_to=None):
            calls.append({"chat_id": chat_id, "text": text, "reply_to": reply_to})
            return {"ok": True, "message_id": 777}

        monkeypatch.setattr(tg_tools_mod, "_async_send_message", fake_send)
        out = tg_tools_mod.telegram_send_message.invoke(
            {"chat": "Иван", "text": "привет", "reply_to": "55"}
        )
        assert "отправлено" in out
        assert "777" in out
        assert calls == [{"chat_id": 111, "text": "привет", "reply_to": 55}]

    def test_send_error_reported(self, monkeypatch):
        self._setup(monkeypatch)
        monkeypatch.setattr(tg_tools_mod, "_async_list_dialogs",
                            lambda cfg, limit=20: {"dialogs": [
                                {"chat_id": 111, "chat_type": "private", "title": "Иван"},
                            ]})
        monkeypatch.setattr(tg_tools_mod, "_async_send_message",
                            lambda cfg, chat_id, text, reply_to=None: {"error": "timeout"})
        out = tg_tools_mod.telegram_send_message.invoke({"chat": "Иван", "text": "привет"})
        assert "timeout" in out

    def test_bad_reply_to_rejected(self, monkeypatch):
        self._setup(monkeypatch)
        monkeypatch.setattr(tg_tools_mod, "_async_list_dialogs",
                            lambda cfg, limit=20: {"dialogs": [
                                {"chat_id": 111, "chat_type": "private", "title": "Иван"},
                            ]})
        out = tg_tools_mod.telegram_send_message.invoke(
            {"chat": "Иван", "text": "привет", "reply_to": "abc"}
        )
        assert "числовым" in out


# --- _error_message ---

class TestErrorMessage:
    def test_flood_wait(self):
        from pyrogram import errors

        e = errors.FloodWait(value=30)
        out = tg_client._error_message(e)
        assert "подождать" in out and "30" in out

    def test_session_password_needed(self):
        from pyrogram import errors

        out = tg_client._error_message(errors.SessionPasswordNeeded(value="x"))
        assert "двухфакторной" in out

    def test_session_expired(self):
        from pyrogram import errors

        out = tg_client._error_message(errors.Unauthorized(value="x"))
        assert "недействительна" in out

    def test_timeout(self):
        out = tg_client._error_message(TimeoutError("x"))
        assert "таймаут" in out

    def test_generic(self):
        out = tg_client._error_message(RuntimeError("boom"))
        assert "Ошибка Telegram" in out and "boom" in out
