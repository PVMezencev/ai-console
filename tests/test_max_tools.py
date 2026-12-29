"""Тесты для max_tools (без сети): чистая логика + mock-клиент."""

import asyncio
import os
import sys
from unittest.mock import AsyncMock

import pytest

import max_tools.client as max_client
from max_tools.config import NOT_CONFIGURED, get_max_config
from max_tools.messages import (
    chat_display_name,
    collect_sender_ids,
    filter_real_chats,
    format_message,
    format_time,
    list_chat_lines,
    resolve_chat,
    sender_names_from_response,
)
import max_tools.tools as max_tools_mod


# --- config ---

class TestGetMaxConfig:
    def test_missing_token_returns_none(self, monkeypatch):
        monkeypatch.delenv("MAX_TOKEN", raising=False)
        monkeypatch.delenv("MAX_DEVICE_ID", raising=False)
        assert get_max_config() is None

    def test_token_only(self, monkeypatch):
        monkeypatch.setenv("MAX_TOKEN", "tok123")
        monkeypatch.delenv("MAX_DEVICE_ID", raising=False)
        cfg = get_max_config()
        assert cfg.token == "tok123"
        assert cfg.device_id is None

    def test_device_id(self, monkeypatch):
        monkeypatch.setenv("MAX_TOKEN", "tok123")
        monkeypatch.setenv("MAX_DEVICE_ID", "dev-42")
        cfg = get_max_config()
        assert cfg.device_id == "dev-42"


# --- messages ---

class TestMessages:
    def test_filter_real_chats(self):
        chats = [
            {"id": 0, "title": "Избранное", "restrictions": 0},
            {"id": 1, "title": "Служебный", "restrictions": 64},
            {"id": 2, "title": "Реальный"},
        ]
        assert [c["id"] for c in filter_real_chats(chats)] == [2]

    def test_display_name_title_and_fallback(self):
        assert chat_display_name({"id": 1, "title": "Иван"}) == "Иван"
        assert chat_display_name({"id": 1, "member": {"names": [{"name": "Анна"}]}}) == "Анна"
        assert chat_display_name({"id": 7}) == "Чат 7"

    def test_list_chat_lines(self):
        lines = list_chat_lines([{"id": 1, "title": "Иван", "type": "DIALOG"},
                                  {"id": 2, "member": {"names": [{"name": "Анна"}]}, "type": "CHAT", "participantsCount": 5}])
        assert lines[0].startswith("1.")
        assert "Иван" in lines[0] and "id=1" in lines[0]
        assert "Анна" in lines[1] and "(5 участников)" in lines[1]

    def test_resolve_chat_by_id(self):
        chats = [{"id": 11, "title": "Иван"}, {"id": 22, "title": "Анна"}]
        chat, error = resolve_chat(chats, "22")
        assert error is None and chat["id"] == 22

    def test_resolve_chat_by_name_substring(self):
        chats = [{"id": 11, "title": "Иван"}, {"id": 22, "title": "Анна"}]
        chat, error = resolve_chat(chats, "ван")
        assert error is None and chat["id"] == 11

    def test_resolve_chat_ambiguous(self):
        chats = [{"id": 1, "title": "Иван-1"}, {"id": 2, "title": "Иван-2"}]
        chat, error = resolve_chat(chats, "ван")
        assert chat is None
        assert "Несколько" in error and "Иван-1" in error

    def test_resolve_chat_not_found(self):
        chat, error = resolve_chat([{"id": 1, "title": "Иван"}], "Ольга")
        assert chat is None and "не найден" in error

    def test_resolve_chat_bad_id(self):
        chat, error = resolve_chat([{"id": 1, "title": "Иван"}], "999")
        assert chat is None and "не найден" in error

    def test_format_time(self):
        assert format_time(0) != "" or True  # just must not raise
        assert ":" in format_time(0)

    def test_format_message(self):
        msg = {"text": "Привет", "time": 1735000000000, "sender": 42}
        assert "Привет" in format_message(msg, {42: "Иван"})
        assert "Иван" in format_message(msg, {42: "Иван"})
        assert "User 42" in format_message(msg, {})
        # пустой текст — пустая строка
        assert format_message({"text": "", "time": 0}, {}) == ""

    def test_collect_sender_ids(self):
        msgs = [{"sender": 1}, {"sender": None}, {"sender": 2}, {"sender": 1}]
        assert sorted(collect_sender_ids(msgs)) == [1, 2]

    def test_sender_names_from_response(self):
        resp = {"payload": {"contacts": [
            {"id": 1, "names": [{"name": "Иван"}]},
            {"id": 2, "names": []},
            {"id": None},
        ]}}
        assert sender_names_from_response(resp) == {1: "Иван"}
        assert sender_names_from_response({"payload": {}}) == {}
        assert sender_names_from_response({}) == {}


# --- tools: sync-обёртки с mock'анными async-функциями ---

class TestMaxListChatsTool:
    def test_not_configured(self, monkeypatch):
        monkeypatch.delenv("MAX_TOKEN", raising=False)
        out = max_tools_mod.max_list_chats.invoke({"limit": 20})
        assert "MAX-аккаунт не настроен" in out

    def test_list_output(self, monkeypatch):
        monkeypatch.setenv("MAX_TOKEN", "tok")
        fake_result = {"chats": [
            {"id": 0, "title": "Избранное"},
            {"id": 1, "title": "Иван", "type": "DIALOG"},
            {"id": 2, "member": {"names": [{"name": "Ра"}]}, "type": "CHAT"},
        ]}
        monkeypatch.setattr(max_tools_mod, "_async_list_chats", lambda cfg: fake_result)
        # _async_list_chats вызывает asyncio.run — используем sync-replacement
        monkeypatch.setattr(max_tools_mod, "_run", lambda coro: coro)
        out = max_tools_mod.max_list_chats.invoke({"limit": 20})
        assert "Иван" in out
        assert "Ра" in out
        assert "Избранное" not in out
        assert "id=1" in out


class TestMaxReadChatTool:
    def _setup(self, monkeypatch):
        monkeypatch.setenv("MAX_TOKEN", "tok")
        monkeypatch.setattr(max_tools_mod, "_run", lambda coro: coro)

    def test_not_configured(self, monkeypatch):
        monkeypatch.delenv("MAX_TOKEN", raising=False)
        out = max_tools_mod.max_read_chat.invoke({"chat": "Иван"})
        assert "MAX-аккаунт не настроен" in out

    def test_chat_not_found(self, monkeypatch):
        self._setup(monkeypatch)
        monkeypatch.setattr(max_tools_mod, "_async_list_chats", lambda cfg: {"chats": []})
        out = max_tools_mod.max_read_chat.invoke({"chat": "Нет"})
        assert "не найден" in out

    def test_success(self, monkeypatch):
        self._setup(monkeypatch)
        monkeypatch.setattr(max_tools_mod, "_async_list_chats",
                            lambda cfg: {"chats": [{"id": 1, "title": "Иван", "type": "DIALOG"}]})
        monkeypatch.setattr(max_tools_mod, "_async_read_chat",
                            lambda cfg, chat_id, count: {
                                "chat_id": chat_id,
                                "sender_names": {1: "Иван"},
                                "messages": [
                                    {"id": 10, "text": "Привет", "time": 1735000000000, "sender": 1},
                                    {"id": 11, "text": "", "time": 1735000001000, "sender": 1},
                                    {"id": 12, "text": "Как дела?", "time": 1735000002000, "sender": 1},
                                ]})
        out = max_tools_mod.max_read_chat.invoke({"chat": "Иван", "count": 15})
        assert "Иван" in out
        assert "Привет" in out
        assert "Как дела?" in out

    def test_read_error_reported(self, monkeypatch):
        self._setup(monkeypatch)
        monkeypatch.setattr(max_tools_mod, "_async_list_chats",
                            lambda cfg: {"chats": [{"id": 1, "title": "Иван"}]})
        monkeypatch.setattr(max_tools_mod, "_async_read_chat",
                            lambda cfg, chat_id, count: {"error": "обрыв"})
        out = max_tools_mod.max_read_chat.invoke({"chat": "Иван"})
        assert "обрыв" in out


class TestMaxSendMessageTool:
    def _setup(self, monkeypatch):
        monkeypatch.setenv("MAX_TOKEN", "tok")
        monkeypatch.setattr(max_tools_mod, "_run", lambda coro: coro)

    def test_not_configured(self, monkeypatch):
        monkeypatch.delenv("MAX_TOKEN", raising=False)
        out = max_tools_mod.max_send_message.invoke({"chat": "Иван", "text": "привет"})
        assert "MAX-аккаунт не настроен" in out

    def test_empty_text_asks_clarification(self, monkeypatch):
        self._setup(monkeypatch)
        monkeypatch.setattr(max_tools_mod, "_async_list_chats",
                            lambda cfg: {"chats": [{"id": 1, "title": "Иван"}]})
        out = max_tools_mod.max_send_message.invoke({"chat": "Иван", "text": ""})
        assert "Какой текст отправить" in out
        assert "Иван" in out

    def test_chat_not_found(self, monkeypatch):
        self._setup(monkeypatch)
        monkeypatch.setattr(max_tools_mod, "_async_list_chats",
                            lambda cfg: {"chats": []})
        out = max_tools_mod.max_send_message.invoke({"chat": "Неотождествленный", "text": "привет"})
        assert "не найден" in out

    def test_successful_send(self, monkeypatch):
        self._setup(monkeypatch)
        sent = []
        monkeypatch.setattr(max_tools_mod, "_async_list_chats",
                            lambda cfg: {"chats": [{"id": 1, "title": "Иван"}]})
        def fake_send(cfg, chat_id, text, reply_to=None):
            sent.append({"chat_id": chat_id, "text": text, "reply_to": reply_to})
            return {"ok": True}
        monkeypatch.setattr(max_tools_mod, "_async_send_message", fake_send)
        out = max_tools_mod.max_send_message.invoke({"chat": "Иван", "text": "Привет!", "reply_to": "555"})
        assert "✅" in out
        assert sent == [{"chat_id": 1, "text": "Привет!", "reply_to": "555"}]

    def test_send_failure_reported(self, monkeypatch):
        self._setup(monkeypatch)
        monkeypatch.setattr(max_tools_mod, "_async_list_chats",
                            lambda cfg: {"chats": [{"id": 1, "title": "Иван"}]})
        monkeypatch.setattr(max_tools_mod, "_async_send_message",
                            lambda cfg, cid, text, reply_to=None: {"error": "timeout"})
        out = max_tools_mod.max_send_message.invoke({"chat": "Иван", "text": "Привет!"})
        assert "❌" in out and "timeout" in out


# --- асинхронные функции клиентского слоя (fake MaxClient) ---

class TestClientLayer:
    def test_list_chats_with_fake_client(self, monkeypatch):
        class FakeClient:
            def __init__(self):
                self._cached_chats = None
            def get_cached_chats(self):
                return self._cached_chats
            async def connect(self):
                return None
            async def login_by_token(self, token, device_id=None):
                self._cached_chats = {"payload": {"chats": [{"id": 1, "title": "Иван"}]}}
                return {}
            async def disconnect(self):
                return None

        monkeypatch.setattr(max_client, "MaxClient", FakeClient)
        from max_tools.config import MaxConfig
        cfg = MaxConfig(token="tok", device_id=None)
        result = asyncio.run(max_client.list_chats(cfg))
        assert result == {"chats": [{"id": 1, "title": "Иван"}]}

    def test_login_failure_returned_as_error(self, monkeypatch):
        class FailClient:
            def __init__(self):
                self._cached_chats = None
            async def connect(self):
                return None
            async def login_by_token(self, token, device_id=None):
                raise Exception("bad token")
            async def disconnect(self):
                return None

        monkeypatch.setattr(max_client, "MaxClient", FailClient)
        from max_tools.config import MaxConfig
        result = asyncio.run(max_client.list_chats(MaxConfig(token="tok")))
        assert "error" in result and "bad token" in result["error"]

    def test_send_message_error_payload(self, monkeypatch):
        class FakeClient:
            def __init__(self):
                self._cached_chats = {"payload": {"chats": []}}
            async def connect(self):
                return None
            async def login_by_token(self, token, device_id=None):
                return {}
            async def disconnect(self):
                return None
            async def invoke_method(self, opcode, payload, retries=2):
                return {"opcode": opcode, "payload": {"error": "not allowed"}}

        monkeypatch.setattr(max_client, "MaxClient", FakeClient)
        from max_tools.config import MaxConfig
        result = asyncio.run(max_client.send_message_to_chat(MaxConfig(token="tok"), 1, "текст"))
        assert result == {"error": "not allowed"}

    def test_read_chat_sender_resolution_failure_swallowed(self, monkeypatch):
        class FakeClient:
            def __init__(self):
                self._cached_chats = None
            async def connect(self):
                return None
            async def login_by_token(self, token, device_id=None):
                return {}
            async def disconnect(self):
                return None
            async def invoke_method(self, opcode, payload, retries=2):
                return {"opcode": opcode, "payload": {
                    "messages": [{"id": 1, "text": "hi", "time": 1735000000000, "sender": 1}]}}

        async def fake_resolve(client, ids):
            raise Exception("resolve failed")

        monkeypatch.setattr(max_client, "MaxClient", FakeClient)
        monkeypatch.setattr(max_client, "resolve_users", fake_resolve)
        from max_tools.config import MaxConfig
        result = asyncio.run(max_client.read_chat(MaxConfig(token="tok"), 1, 10))
        assert result["chat_id"] == 1
        # ошибка резолва поглощается — формы имён пустые, сообщения целые
        assert result["sender_names"] == {}
        assert len(result["messages"]) == 1
