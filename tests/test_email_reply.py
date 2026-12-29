"""Тесты для email_tools.reply (поиск цели, сборка ответа, отправка).

Без сети: IMAP/SMTP замоканы.
"""

import os
import smtplib
import sys
from email.message import EmailMessage
from unittest.mock import MagicMock, patch

import pytest

import email_tools.reply as reply_mod
from email_tools.send import (
    build_reply_message,
    get_smtp_config,
    send_reply,
)

ORIGINAL = {
    "uid": 42,
    "subject": "Отчёт за неделю",
    "sender": "ivan@example.com",
    "date": "2026-12-20 10:00:00",
    "message_id": "<abc123@example.com>",
    "body": "Здравствуйте! По отчёту: всё в порядке.\nИ ещё пара слов.",
}


# --- build_reply_message ---

class TestBuildReplyMessage:
    def test_basic_headers_and_quote(self):
        msg = build_reply_message(ORIGINAL, "Хорошо, спасибо.", "me@example.com")
        assert isinstance(msg, EmailMessage)
        assert msg["From"] == "me@example.com"
        assert msg["To"] == ORIGINAL["sender"]
        assert msg["Subject"] == "Re: Отчёт за неделю"
        assert msg["In-Reply-To"] == ORIGINAL["message_id"]
        assert msg["References"] == ORIGINAL["message_id"]
        body = msg.get_content()
        assert "Хорошо, спасибо." in body
        assert "— ivan@example.com" in body
        assert "> Здравствуйте!" in body

    def test_subject_re_prefix_deduped(self):
        for subject in ("Re: something", "RE: something", "re: something"):
            msg = build_reply_message({**ORIGINAL, "subject": subject}, "x", "me@example.com")
            assert msg["Subject"] == "Re: something"

    def test_no_message_id_no_inreplyto(self):
        msg = build_reply_message({**ORIGINAL, "message_id": None}, "x", "me@example.com")
        assert msg["In-Reply-To"] is None
        assert msg["References"] is None

    def test_long_body_is_truncated(self):
        long_body = "x" * 5000
        msg = build_reply_message({**ORIGINAL, "body": long_body}, "x", "me@example.com")
        body = msg.get_content()
        assert "…" in body
        # вся длинная цитируемая секция ограничена (не 5000+ символов подряд)
        assert "x" * 2000 not in body


# --- get_smtp_config ---

class TestGetSmtpConfig:
    def test_missing_env_returns_none(self, monkeypatch):
        for key in ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM", "SMTP_USE_SSL"):
            monkeypatch.delenv(key, raising=False)
        assert get_smtp_config() is None

    def test_minimal_config_defaults(self, monkeypatch):
        monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
        monkeypatch.setenv("SMTP_USER", "me@example.com")
        monkeypatch.setenv("SMTP_PASSWORD", "secret")
        monkeypatch.delenv("SMTP_PORT", raising=False)
        monkeypatch.delenv("SMTP_FROM", raising=False)
        monkeypatch.delenv("SMTP_USE_SSL", raising=False)
        cfg = get_smtp_config()
        assert cfg["host"] == "smtp.example.com"
        assert cfg["port"] == 587
        assert cfg["from_addr"] == "me@example.com"
        assert cfg["use_ssl"] is False

    def test_ssl_and_from_overrides(self, monkeypatch):
        monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
        monkeypatch.setenv("SMTP_PORT", "465")
        monkeypatch.setenv("SMTP_USER", "me@example.com")
        monkeypatch.setenv("SMTP_PASSWORD", "secret")
        monkeypatch.setenv("SMTP_USE_SSL", "true")
        monkeypatch.setenv("SMTP_FROM", "sender@example.com")
        cfg = get_smtp_config()
        assert cfg["port"] == 465
        assert cfg["use_ssl"] is True
        assert cfg["from_addr"] == "sender@example.com"


# --- find_target ---

class TestFindTarget:
    def _emails(self):
        return [
            {"uid": 1, "subject": "Привет", "sender": "alice@example.com", "date": "d", "message_id": None, "body": "b"},
            {"uid": 2, "subject": "Отчёт от Ивана", "sender": "bob@example.com", "date": "d", "message_id": None, "body": "b"},
            {"uid": 3, "subject": "Привет", "sender": "ivan@example.com", "date": "d", "message_id": None, "body": "b"},
        ]

    def test_exact_uid_match(self):
        result = reply_mod.find_target(self._emails(), "2")
        assert result["status"] == "ok"
        assert result["match"]["uid"] == 2

    def test_exact_uid_not_found(self):
        result = reply_mod.find_target(self._emails(), "999")
        assert result["status"] == "not_found"

    def test_subject_substring_single_match(self):
        result = reply_mod.find_target(self._emails(), "отчёт")
        assert result["status"] == "ok"
        assert result["match"]["uid"] == 2

    def test_sender_substring_ambiguous(self):
        result = reply_mod.find_target(self._emails(), "привет")
        assert result["status"] == "ambiguous"
        assert len(result["matches"]) == 2

    def test_not_found(self):
        result = reply_mod.find_target(self._emails(), "zzzz")
        assert result["status"] == "not_found"

    def test_empty_selector(self):
        result = reply_mod.find_target(self._emails(), "")
        assert result["status"] == "not_found"


# --- tool flow (замоканные I/O) ---

def _fake_search(emails):
    def _search(limit=30):
        return emails
    return _search


class TestReplyTool:
    def test_missing_imap_config(self, monkeypatch):
        monkeypatch.delenv("IMAP_HOST", raising=False)
        monkeypatch.delenv("IMAP_USER", raising=False)
        monkeypatch.delenv("IMAP_PASSWORD", raising=False)
        out = reply_mod._reply_email("1", "тест")
        assert "IMAP не настроен" in out

    def test_ambiguous_lists_matches(self, monkeypatch):
        for key in ("IMAP_HOST", "IMAP_USER", "IMAP_PASSWORD"):
            monkeypatch.setenv(key, "x")
        emails = [
            {"uid": 1, "subject": "Письмо А", "sender": "alice@example.com", "date": "d", "message_id": None, "body": "b"},
            {"uid": 2, "subject": "Письмо Б", "sender": "alice@example.com", "date": "d", "message_id": None, "body": "b"},
        ]
        monkeypatch.setattr(reply_mod, "search_inbox", _fake_search(emails))
        out = reply_mod._reply_email("alice", "текст")
        assert "несколько" in out
        assert "UID 1" in out and "UID 2" in out

    def test_not_found(self, monkeypatch):
        for key in ("IMAP_HOST", "IMAP_USER", "IMAP_PASSWORD"):
            monkeypatch.setenv(key, "x")
        monkeypatch.setattr(reply_mod, "search_inbox", _fake_search([]))
        out = reply_mod._reply_email("несуществующее", "текст")
        assert "не найдено" in out

    def test_missing_text_asks_for_clarification(self, monkeypatch):
        for key in ("IMAP_HOST", "IMAP_USER", "IMAP_PASSWORD"):
            monkeypatch.setenv(key, "x")
        monkeypatch.setattr(reply_mod, "search_inbox", _fake_search([ORIGINAL]))
        out = reply_mod._reply_email("Отчёт", None)
        assert "Какой текст ответа" in out
        assert "Иван" in out or "ivan" in out

    def test_missing_smtp_config(self, monkeypatch):
        for key in ("IMAP_HOST", "IMAP_USER", "IMAP_PASSWORD"):
            monkeypatch.setenv(key, "x")
        for key in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM", "SMTP_USE_SSL"):
            monkeypatch.delenv(key, raising=False)
        monkeypatch.setattr(reply_mod, "search_inbox", _fake_search([ORIGINAL]))
        out = reply_mod._reply_email("Отчёт", "текст ответа")
        assert "SMTP не настроен" in out

    def test_successful_send(self, monkeypatch):
        for key in ("IMAP_HOST", "IMAP_USER", "IMAP_PASSWORD"):
            monkeypatch.setenv(key, "x")
        monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
        monkeypatch.setenv("SMTP_USER", "me@example.com")
        monkeypatch.setenv("SMTP_PASSWORD", "secret")
        monkeypatch.setattr(reply_mod, "search_inbox", _fake_search([ORIGINAL]))
        calls = []
        monkeypatch.setattr(reply_mod, "send_reply", lambda match, text: calls.append((match, text)) or "ok")
        out = reply_mod._reply_email("Отчёт", "текст ответа")
        assert "✅" in out
        assert "отправлен" in out
        assert calls == [(ORIGINAL, "текст ответа")]

    def test_send_failure_reported(self, monkeypatch):
        for key in ("IMAP_HOST", "IMAP_USER", "IMAP_PASSWORD"):
            monkeypatch.setenv(key, "x")
        monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
        monkeypatch.setenv("SMTP_USER", "me@example.com")
        monkeypatch.setenv("SMTP_PASSWORD", "secret")
        monkeypatch.setattr(reply_mod, "search_inbox", _fake_search([ORIGINAL]))
        def _boom(match, text):
            raise RuntimeError("нет соединения")
        monkeypatch.setattr(reply_mod, "send_reply", _boom)
        out = reply_mod._reply_email("Отчёт", "текст ответа")
        assert "❌" in out and "нет соединения" in out


# --- отправка через smtplib (замоканный) ---

class TestSendReply:
    def test_starttls_flow(self, monkeypatch):
        cfg = {
            "host": "smtp.example.com", "port": 587, "user": "me@example.com",
            "password": "secret", "use_ssl": False, "from_addr": "me@example.com",
        }
        smtp = MagicMock()
        monkeypatch.setattr(smtplib, "SMTP", lambda *a, **kw: MagicMock(__enter__=lambda s: smtp, __exit__=MagicMock(return_value=False)))
        msg = send_reply(ORIGINAL, "ответ", cfg)
        assert msg["To"] == ORIGINAL["sender"]
        smtp.send_message.assert_called_once()

    def test_ssl_flow(self, monkeypatch):
        cfg = {
            "host": "smtp.example.com", "port": 465, "user": "me@example.com",
            "password": "secret", "use_ssl": True, "from_addr": "me@example.com",
        }
        smtp = MagicMock()
        monkeypatch.setattr(smtplib, "SMTP_SSL", lambda *a, **kw: MagicMock(__enter__=lambda s: smtp, __exit__=MagicMock(return_value=False)))
        send_reply(ORIGINAL, "ответ", cfg)
        smtp.login.assert_called_once_with("me@example.com", "secret")
