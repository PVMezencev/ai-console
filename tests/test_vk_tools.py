"""Тесты для vk_tools (без сети): чистая логика + mock-клиент."""

import sys
from datetime import datetime

import pytest
from vkx import (
    VKCaptchaError,
    VKError,
    VKHttpError,
    VKInvalidTokenError,
    VKPermissionError,
    VKRateLimitError,
    VKTimeoutError,
    VKTransportError,
)

import vk_tools.client as vk_client
import vk_tools.tools as vk_tools_mod
from vk_tools.config import NOT_CONFIGURED, get_vk_config
from vk_tools.messages import (
    conversation_icon,
    display_name,
    format_message_line,
    format_time_value,
    message_snippet,
    resolve_conversation,
    sender_name_from_profile,
)


# --- config ---

class TestGetVkConfig:
    def test_missing_everything_returns_none(self, monkeypatch):
        monkeypatch.delenv("VK_TOKEN", raising=False)
        monkeypatch.delenv("VK_COOKIES_JSON", raising=False)
        assert get_vk_config() is None

    def test_token_only(self, monkeypatch):
        monkeypatch.setenv("VK_TOKEN", "tok123")
        monkeypatch.delenv("VK_COOKIES_JSON", raising=False)
        cfg = get_vk_config()
        assert cfg.token == "tok123"
        assert cfg.cookie_raw is None

    def test_cookies_inline_json(self, monkeypatch):
        monkeypatch.setenv("VK_COOKIES_JSON", '{"p": "x", "remixsid": "y"}')
        monkeypatch.delenv("VK_TOKEN", raising=False)
        cfg = get_vk_config()
        assert cfg.cookie_raw == '{"p": "x", "remixsid": "y"}'
        assert cfg.parse_cookies_payload() == {"p": "x", "remixsid": "y"}

    def test_cookies_vkqr_inline_json(self, monkeypatch):
        monkeypatch.setenv(
            "VK_COOKIES_JSON",
            '{"cookies": [{"created_at": 1700000000, "p": "a", "remixsid": "b"}]}',
        )
        cfg = get_vk_config()
        payload = cfg.parse_cookies_payload()
        assert isinstance(payload, dict)
        assert payload["cookies"][0]["p"] == "a"

    def test_cookies_file_path_kept_as_string(self, monkeypatch):
        monkeypatch.setenv("VK_COOKIES_JSON", "/tmp/cookies.json")
        cfg = get_vk_config()
        assert cfg.parse_cookies_payload() == "/tmp/cookies.json"

    def test_timeout_default(self, monkeypatch):
        monkeypatch.delenv("VK_TIMEOUT", raising=False)
        monkeypatch.setenv("VK_TOKEN", "tok")
        assert get_vk_config().timeout == 30.0

    def test_timeout_parsed(self, monkeypatch):
        monkeypatch.setenv("VK_TOKEN", "tok")
        monkeypatch.setenv("VK_TIMEOUT", "10.5")
        assert get_vk_config().timeout == 10.5

    def test_timeout_invalid_falls_back(self, monkeypatch):
        monkeypatch.setenv("VK_TOKEN", "tok")
        monkeypatch.setenv("VK_TIMEOUT", "не-число")
        assert get_vk_config().timeout == 30.0


# --- messages: чистая логика ---

class TestMessages:
    def test_conversation_icon(self):
        assert conversation_icon("user") == "👤"
        assert conversation_icon("chat") == "👥"
        assert conversation_icon("group") == "📢"
        assert conversation_icon("email") == "📧"
        assert conversation_icon("something") == "💬"

    def test_format_time_value(self):
        assert format_time_value(datetime(2025, 5, 14, 12, 30)) == "14.05 12:30"
        assert format_time_value("2025-05-14T12:30:00") == "14.05 12:30"
        assert format_time_value("") == ""
        assert format_time_value(None) == ""
        assert format_time_value("не-дата") == "не-дата"

    def test_message_snippet_truncates(self):
        assert message_snippet("короткий текст") == "короткий текст"
        long_text = "слово " * 30
        assert len(message_snippet(long_text, 50)) == 50
        assert message_snippet("") == ""
        assert message_snippet(None) == ""
        # новые строки сворачиваются
        assert message_snippet("строка1\nстрока2") == "строка1 строка2"

    def test_display_name_user(self):
        assert display_name({"peer_type": "user", "peer_id": 1, "name": "Иван Петров"}) == "Иван Петров"
        assert display_name({"peer_type": "user", "peer_id": 42}) == "Пользователь 42"

    def test_display_name_chat(self):
        assert display_name({"peer_type": "chat", "peer_id": 2_000_000_099, "local_id": 99}) == "Чат 99"
        assert display_name({"peer_type": "chat", "peer_id": 2_000_000_099}) == "Чат 99"

    def test_display_name_group(self):
        assert display_name({"peer_type": "group", "peer_id": -123, "name": "Компания"}) == "Компания"
        assert display_name({"peer_type": "group", "peer_id": -123}) == "Сообщество 123"

    def test_resolve_conversation_by_peer_id(self):
        convs = [{"peer_id": 111, "peer_type": "user", "name": "Иван"},
                 {"peer_id": 222, "peer_type": "chat", "local_id": 2}]
        conv, error = resolve_conversation(convs, "222")
        assert error is None and conv["peer_id"] == 222

    def test_resolve_conversation_by_local_id(self):
        convs = [{"peer_id": 111, "peer_type": "user", "name": "Иван"},
                 {"peer_id": 2_000_000_042, "peer_type": "chat", "local_id": 42}]
        conv, error = resolve_conversation(convs, "42")
        assert error is None and conv["peer_id"] == 2_000_000_042

    def test_resolve_conversation_by_index(self):
        convs = [{"peer_id": 111, "peer_type": "user", "name": "Иван"},
                 {"peer_id": 222, "peer_type": "user", "name": "Анна"}]
        conv, error = resolve_conversation(convs, "2")
        assert error is None and conv["peer_id"] == 222

    def test_resolve_conversation_by_name_substring(self):
        convs = [{"peer_id": 111, "peer_type": "user", "name": "Иван Петров"},
                 {"peer_id": 222, "peer_type": "user", "name": "Анна Сидорова"}]
        conv, error = resolve_conversation(convs, "анна")
        assert error is None and conv["peer_id"] == 222

    def test_resolve_conversation_ambiguous(self):
        convs = [{"peer_id": 1, "peer_type": "user", "name": "Иван-1"},
                 {"peer_id": 2, "peer_type": "user", "name": "Иван-2"}]
        conv, error = resolve_conversation(convs, "ван")
        assert conv is None
        assert "Кандидаты" in error and "Иван-1" in error and "Иван-2" in error

    def test_resolve_conversation_not_found(self):
        conv, error = resolve_conversation([{"peer_id": 1, "peer_type": "user", "name": "Иван"}], "Ольга")
        assert conv is None and "не найден" in error

    def test_resolve_conversation_empty_ref(self):
        conv, error = resolve_conversation([{"peer_id": 1}], "  ")
        assert conv is None and error

    def test_format_message_line_out_is_user(self):
        msg = {"text": "привет", "date": "14.05 12:30", "out": True, "from_id": 999}
        assert "Вы: привет" in format_message_line(msg, {999: "Иван"}, me_id=None)

    def test_format_message_line_me_id(self):
        msg = {"text": "привет", "date": "14.05 12:30", "out": False, "from_id": 5}
        assert "Вы: привет" in format_message_line(msg, {}, me_id=5)

    def test_format_message_line_sender_unknown(self):
        msg = {"text": "текст", "date": "14.05 12:30", "out": False, "from_id": 77}
        assert "Пользователь 77: текст" in format_message_line(msg, {}, me_id=5)

    def test_format_message_line_deleted(self):
        msg = {"text": "текст", "date": "", "out": False, "from_id": 5, "deleted": True}
        assert "[удалено]" in format_message_line(msg, {}, me_id=None)

    def test_format_message_line_empty(self):
        assert format_message_line({"text": "", "date": ""}, {}, None) == ""

    def test_sender_name_from_profile(self):
        class FakeProfile:
            first_name = "Иван"
            last_name = "Петров"
            domain = "ivanov"

        assert sender_name_from_profile(FakeProfile()) == "Иван Петров"
        assert sender_name_from_profile({"first_name": "Анна", "last_name": "", "domain": ""}) == "Анна"
        assert sender_name_from_profile({"first_name": "", "last_name": "", "domain": "ivanov"}) == "@ivanov"
        assert sender_name_from_profile({"first_name": "", "last_name": "", "domain": ""}) is None


# --- _error_message ---

class TestErrorMessage:
    def test_invalid_token(self):
        e = VKInvalidTokenError("bad")
        assert "обновите" in vk_client._error_message(e)

    def test_captcha(self):
        e = VKCaptchaError("captcha")
        assert "капчу" in vk_client._error_message(e)

    def test_permission(self):
        e = VKPermissionError("denied")
        assert "доступе" in vk_client._error_message(e)

    def test_timeout(self):
        e = VKTimeoutError("timeout")
        assert "таймаут" in vk_client._error_message(e)

    def test_rate_limit(self):
        e = VKRateLimitError("slow down")
        assert "троттлинг" in vk_client._error_message(e)

    def test_transport(self):
        e = VKTransportError("conn refused")
        assert "Сетевая ошибка" in vk_client._error_message(e)

    def test_http(self):
        e = VKHttpError("500", status_code=500)
        assert "HTTP-ошибка" in vk_client._error_message(e)

    def test_generic(self):
        e = VKError("что-то сломалось")
        assert "что-то сломалось" in vk_client._error_message(e)

    def test_plain_exception(self):
        assert "Ошибка VK" in vk_client._error_message(RuntimeError("boom"))


# --- tools: sync-обёртки с mock'анными async-функциями ---

class TestVkListTool:
    def test_not_configured(self, monkeypatch):
        monkeypatch.delenv("VK_TOKEN", raising=False)
        monkeypatch.delenv("VK_COOKIES_JSON", raising=False)
        out = vk_tools_mod.vk_list_conversations.invoke({"limit": 20})
        assert "VK-аккаунт не настроен" in out

    def test_empty(self, monkeypatch):
        monkeypatch.setenv("VK_TOKEN", "tok")
        monkeypatch.setattr(vk_tools_mod, "_run", lambda coro: coro)
        monkeypatch.setattr(vk_tools_mod, "_async_list_conversations",
                            lambda cfg, limit=20: {"conversations": []})
        out = vk_tools_mod.vk_list_conversations.invoke({"limit": 20})
        assert "нет диалогов" in out

    def test_list_output(self, monkeypatch):
        monkeypatch.setenv("VK_TOKEN", "tok")
        monkeypatch.setattr(vk_tools_mod, "_run", lambda coro: coro)
        monkeypatch.setattr(vk_tools_mod, "_async_list_conversations",
                            lambda cfg, limit=20: {"conversations": [
                                {"peer_id": 111, "peer_type": "user", "name": "Иван",
                                 "unread_count": 2, "last_message_text": "привет", "last_message_date": "14.05 12:30"},
                                {"peer_id": 2_000_000_099, "peer_type": "chat", "local_id": 99,
                                 "unread_count": 0, "last_message_text": "", "last_message_date": ""},
                            ]})
        out = vk_tools_mod.vk_list_conversations.invoke({"limit": 20})
        assert "Иван" in out
        assert "peer_id 111" in out
        assert "Чат 99" in out
        assert "непрочитано: 2" in out
        assert "привет" in out


class TestVkReadTool:
    def _setup(self, monkeypatch):
        monkeypatch.setenv("VK_TOKEN", "tok")
        monkeypatch.setattr(vk_tools_mod, "_run", lambda coro: coro)

    def test_not_configured(self, monkeypatch):
        monkeypatch.delenv("VK_TOKEN", raising=False)
        monkeypatch.delenv("VK_COOKIES_JSON", raising=False)
        out = vk_tools_mod.vk_read_messages.invoke({"conversation": "любой"})
        assert "VK-аккаунт не настроен" in out

    def test_not_found(self, monkeypatch):
        self._setup(monkeypatch)
        monkeypatch.setattr(vk_tools_mod, "_async_list_conversations",
                            lambda cfg, limit=20: {"conversations": []})
        out = vk_tools_mod.vk_read_messages.invoke({"conversation": "Нет"})
        assert "не найден" in out

    def test_success(self, monkeypatch):
        self._setup(monkeypatch)
        monkeypatch.setattr(vk_tools_mod, "_async_list_conversations",
                            lambda cfg, limit=20: {"conversations": [
                                {"peer_id": 111, "peer_type": "user", "name": "Иван"},
                            ]})
        monkeypatch.setattr(vk_tools_mod, "_async_read_messages",
                            lambda cfg, peer_id, count: {
                                "me_id": 5,
                                "sender_names": {111: "Иван Петров"},
                                "messages": [
                                    {"id": 1, "from_id": 111, "text": "привет", "date": "14.05 12:30", "out": False},
                                    {"id": 2, "from_id": 5, "text": "привет", "date": "14.05 12:31", "out": True},
                                    {"id": 3, "from_id": 111, "text": "", "date": "", "out": False},
                                ],
                            })
        out = vk_tools_mod.vk_read_messages.invoke({"conversation": "Иван", "count": 15})
        assert "Иван" in out
        assert "Иван Петров: привет" in out
        assert "Вы: привет" in out

    def test_read_error_reported(self, monkeypatch):
        self._setup(monkeypatch)
        monkeypatch.setattr(vk_tools_mod, "_async_list_conversations",
                            lambda cfg, limit=20: {"conversations": [
                                {"peer_id": 111, "peer_type": "user", "name": "Иван"},
                            ]})
        monkeypatch.setattr(vk_tools_mod, "_async_read_messages",
                            lambda cfg, peer_id, count: {"error": "обрыв"})
        out = vk_tools_mod.vk_read_messages.invoke({"conversation": "Иван"})
        assert "обрыв" in out


class TestVkSendMessageTool:
    def _setup(self, monkeypatch):
        monkeypatch.setenv("VK_TOKEN", "tok")
        monkeypatch.setattr(vk_tools_mod, "_run", lambda coro: coro)

    def test_not_configured(self, monkeypatch):
        monkeypatch.delenv("VK_TOKEN", raising=False)
        monkeypatch.delenv("VK_COOKIES_JSON", raising=False)
        out = vk_tools_mod.vk_send_message.invoke({"conversation": "Иван", "text": "привет"})
        assert "VK-аккаунт не настроен" in out

    def test_empty_text_asks_clarification(self, monkeypatch):
        self._setup(monkeypatch)
        monkeypatch.setattr(vk_tools_mod, "_async_list_conversations",
                            lambda cfg, limit=20: {"conversations": [
                                {"peer_id": 111, "peer_type": "user", "name": "Иван"},
                            ]})
        out = vk_tools_mod.vk_send_message.invoke({"conversation": "Иван", "text": ""})
        assert "Какой текст отправить" in out
        assert "Иван" in out

    def test_not_found(self, monkeypatch):
        self._setup(monkeypatch)
        monkeypatch.setattr(vk_tools_mod, "_async_list_conversations",
                            lambda cfg, limit=20: {"conversations": []})
        out = vk_tools_mod.vk_send_message.invoke({"conversation": "Нет", "text": "привет"})
        assert "не найден" in out

    def test_successful_send(self, monkeypatch):
        self._setup(monkeypatch)
        calls = []
        monkeypatch.setattr(vk_tools_mod, "_async_list_conversations",
                            lambda cfg, limit=20: {"conversations": [
                                {"peer_id": 111, "peer_type": "user", "name": "Иван"},
                            ]})

        def fake_send(cfg, peer_id, text, reply_to=None):
            calls.append({"peer_id": peer_id, "text": text, "reply_to": reply_to})
            return {"ok": True, "message_id": 777}

        monkeypatch.setattr(vk_tools_mod, "_async_send_message", fake_send)
        out = vk_tools_mod.vk_send_message.invoke(
            {"conversation": "Иван", "text": "привет", "reply_to": "55"}
        )
        assert "отправлено" in out
        assert "777" in out
        assert calls == [{"peer_id": 111, "text": "привет", "reply_to": 55}]

    def test_send_error_reported(self, monkeypatch):
        self._setup(monkeypatch)
        monkeypatch.setattr(vk_tools_mod, "_async_list_conversations",
                            lambda cfg, limit=20: {"conversations": [
                                {"peer_id": 111, "peer_type": "user", "name": "Иван"},
                            ]})
        monkeypatch.setattr(vk_tools_mod, "_async_send_message",
                            lambda cfg, peer_id, text, reply_to=None: {"error": "timeout"})
        out = vk_tools_mod.vk_send_message.invoke({"conversation": "Иван", "text": "привет"})
        assert "timeout" in out

    def test_bad_reply_to_rejected(self, monkeypatch):
        self._setup(monkeypatch)
        monkeypatch.setattr(vk_tools_mod, "_async_list_conversations",
                            lambda cfg, limit=20: {"conversations": [
                                {"peer_id": 111, "peer_type": "user", "name": "Иван"},
                            ]})
        out = vk_tools_mod.vk_send_message.invoke(
            {"conversation": "Иван", "text": "привет", "reply_to": "abc"}
        )
        assert "числовым" in out
