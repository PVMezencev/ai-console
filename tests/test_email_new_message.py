"""Тесты для email_tools.new_message (отправка новых писем).

Без сети: SMTP и LLM замоканы.
"""

import os
import sys
from unittest.mock import MagicMock, patch

import pytest

import email_tools.new_message as nm
from email_tools.new_message import (
    ensure_subject,
    parse_recipients,
    send_new_email,
)
from email_tools.send import build_new_message, get_smtp_config

BODY = "Здравствуйте!\n\nПрошу уточнить сроки поставки."
BCCs = []


# --- parse_recipients ---

class TestParseRecipients:
    def test_single(self):
        valid, invalid = parse_recipients("ivan@example.com")
        assert valid == ["ivan@example.com"]
        assert invalid == []

    def test_multiple_comma_and_semicolon(self):
        valid, invalid = parse_recipients("ivan@example.com, anna@example.com; bob@example.com")
        assert valid == ["ivan@example.com", "anna@example.com", "bob@example.com"]
        assert invalid == []

    def test_invalid_separated_from_valid(self):
        valid, invalid = parse_recipients("ivan@example.com, not-an-email")
        assert valid == ["ivan@example.com"]
        assert invalid == ["not-an-email"]

    def test_dedup_preserves_order(self):
        valid, _ = parse_recipients("ivan@example.com, anna@example.com, ivan@example.com")
        assert valid == ["ivan@example.com", "anna@example.com"]

    def test_empty(self):
        valid, invalid = parse_recipients("")
        assert valid == [] and invalid == []

    def test_case_insensitive_dedupe(self):
        valid, _ = parse_recipients("Ivan@example.com, ivan@example.com")
        assert valid == ["ivan@example.com"]


# --- build_new_message ---

class TestBuildNewMessage:
    def test_headers_and_body(self):
        msg = build_new_message("Тема", "Тело", ["ivan@example.com"], ["anna@example.com"], ["bob@example.com"], "me@example.com")
        assert msg["Subject"] == "Тема"
        assert msg["From"] == "me@example.com"
        assert msg["To"] == "ivan@example.com"
        assert msg["Cc"] == "anna@example.com"
        assert msg["Bcc"] == "bob@example.com"
        assert "Тело" in msg.get_content()

    def test_no_cc_bcc(self):
        msg = build_new_message("T", "B", ["a@example.com"], [], [], "me@example.com")
        assert msg["Cc"] is None
        assert msg["Bcc"] is None
        assert msg["To"] == "a@example.com"


# --- ensure_subject ---

@pytest.fixture(autouse=True)
def _no_real_llm(monkeypatch):
    # замоканный ai_console.llm во ВСЕХ тестах файла — никогда не ходить в сеть.
    # По умолчанию get_llm() падает (тесты проверяют fallback-эвристику);
    # конкретные тесты переопределяют этот замок.
    def _get_llm():
        raise RuntimeError("no LLM in tests")
    monkeypatch.setitem(sys.modules, "ai_console.llm", MagicMock(get_llm=_get_llm))


class TestEnsureSubject:
    def test_explicit_subject_passthrough(self):
        subject, how = ensure_subject("любая тема", "Явная тема")
        assert subject == "Явная тема"
        assert how == "explicit"

    def test_explicit_subject_empty_falls_through(self):
        subject, how = ensure_subject("текст письма", "")
        # пустой явный subject — уходит в LLM/эвристику (без ключа LLM — эвристика)
        assert how in ("llm", "heuristic")

    def test_llm_subject(self, monkeypatch):
        class FakeLLM:
            def invoke(self, prompt):
                return MagicMock(content='«Важный вопрос от Ивана»')
        monkeypatch.setitem(__import__("sys").modules, "ai_console.llm", MagicMock(get_llm=lambda: FakeLLM()))
        subject, how = ensure_subject("Тело письма с важной информацией", None)
        assert how == "llm"
        assert "Важный вопрос" in subject
        assert "«" not in subject

    def test_llm_subject_rejected_falls_back(self, monkeypatch):
        monkeypatch.setitem(__import__("sys").modules, "ai_console.llm", MagicMock(get_llm=lambda: MagicMock(invoke=lambda p: MagicMock(content="x"))))
        subject, how = ensure_subject("Первая строка текста письма.\nВторая строка.", None)
        assert how == "heuristic"
        assert subject.startswith("Первая строка")

    def test_llm_error_falls_back_to_heuristic(self, monkeypatch):
        def _boom():
            raise RuntimeError("LLM down")
        monkeypatch.setitem(__import__("sys").modules, "ai_console.llm", MagicMock(get_llm=_boom))
        subject, how = ensure_subject("Линия одна\nЛиния два", None)
        assert how == "heuristic"
        assert subject.startswith("Линия одна")

    def test_heuristic_uses_first_line(self):
        subject, how = ensure_subject("\n\nПервая строка\nВторая строка", None)
        assert how == "heuristic"
        assert subject == "Первая строка"

    def test_empty_body_returns_fallback(self, monkeypatch):
        monkeypatch.setitem(__import__("sys").modules, "ai_console.llm", MagicMock(get_llm=lambda: MagicMock(invoke=lambda p: MagicMock(content=""))))
        subject, how = ensure_subject("", None)
        assert subject == "Новое сообщение"
        assert how == "heuristic"


# --- send_new_email orchestration ---

class TestSendNewEmail:
    def _smtp_env(self, monkeypatch):
        monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
        monkeypatch.setenv("SMTP_USER", "me@example.com")
        monkeypatch.setenv("SMTP_PASSWORD", "secret")
        monkeypatch.delenv("SMTP_PORT", raising=False)
        monkeypatch.delenv("SMTP_FROM", raising=False)
        monkeypatch.delenv("SMTP_USE_SSL", raising=False)

    def test_missing_recipients_clarifies(self, monkeypatch):
        out = send_new_email("", "текст")
        assert "Укажите получателей" in out

    def test_missing_body_clarifies(self, monkeypatch):
        out = send_new_email("ivan@example.com", "")
        assert "Укажите текст письма" in out

    def test_no_valid_recipient_errors(self, monkeypatch):
        self._smtp_env(monkeypatch)
        out = send_new_email("not-an-email", "текст")
        assert "не распознан" in out

    def test_invalid_recipients_do_not_send(self, monkeypatch):
        self._smtp_env(monkeypatch)
        sent = []
        monkeypatch.setattr(nm, "send_message", lambda msg, cfg: sent.append(msg))
        out = send_new_email("ivan@example.com, wrong@", "текст")
        assert "Некорректные" in out
        assert sent == []

    def test_smtp_not_configured(self, monkeypatch):
        for key in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"):
            monkeypatch.delenv(key, raising=False)
        out = send_new_email("ivan@example.com", "текст")
        assert "SMTP не настроен" in out

    def test_send_success_cc_default(self, monkeypatch):
        self._smtp_env(monkeypatch)
        sent = []
        monkeypatch.setattr(nm, "send_message", lambda msg, cfg: sent.append(msg))
        out = send_new_email("ivan@example.com, anna@example.com", "Текст", "Явная тема", False)
        assert "✅" in out
        assert "Копия" in out
        assert len(sent) == 1
        assert sent[0]["To"] == "ivan@example.com"
        assert sent[0]["Cc"] == "anna@example.com"
        assert sent[0]["Bcc"] is None
        assert sent[0]["Subject"] == "Явная тема"

    def test_send_success_bcc(self, monkeypatch):
        self._smtp_env(monkeypatch)
        sent = []
        monkeypatch.setattr(nm, "send_message", lambda msg, cfg: sent.append(msg))
        out = send_new_email("ivan@example.com, anna@example.com", "Текст", "Тема", True)
        assert "✅" in out
        assert "Скрытая копия" in out
        assert sent[0]["Bcc"] == "anna@example.com"
        assert sent[0]["Cc"] is None

    def test_send_failure_reported(self, monkeypatch):
        self._smtp_env(monkeypatch)
        def _boom(msg, cfg):
            raise RuntimeError("соединение отклонено")
        monkeypatch.setattr(nm, "send_message", _boom)
        out = send_new_email("ivan@example.com", "Текст", "Тема")
        assert "❌" in out and "соединение отклонено" in out

    def test_subject_derived_from_body_and_reported(self, monkeypatch):
        self._smtp_env(monkeypatch)
        monkeypatch.setitem(__import__("sys").modules, "ai_console.llm", MagicMock(get_llm=lambda: MagicMock(invoke=lambda p: MagicMock(content="Реакция на ваш вопрос"))))
        sent = []
        monkeypatch.setattr(nm, "send_message", lambda msg, cfg: sent.append(msg))
        out = send_new_email("ivan@example.com", BODY, None, False)
        assert sent[0]["Subject"] == "Реакция на ваш вопрос"
        assert "сформулирована" in out

    def test_send_failure_in_llm_uses_heuristic(self, monkeypatch):
        self._smtp_env(monkeypatch)
        def _boom():
            raise RuntimeError("down")
        monkeypatch.setitem(__import__("sys").modules, "ai_console.llm", MagicMock(get_llm=_boom))
        sent = []
        monkeypatch.setattr(nm, "send_message", lambda msg, cfg: sent.append(msg))
        out = send_new_email("ivan@example.com", "Первая строка текста", None, False)
        assert "эвристически" in out
        assert sent[0]["Subject"] == "Первая строка текста"
