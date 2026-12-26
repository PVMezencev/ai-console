"""Клиент Nextcloud Talk (OCS API): чтение и отправка сообщений.

Паттерн повторяет smm-bot (nextcloud/users.py + src/mail/notify.py):
- чтение: GET  /ocs/v2.php/apps/spreed/api/v1/chat/{token}
- отправка: POST /ocs/v2.php/apps/spreed/api/v1/chat/{token}
- список комнат: GET /ocs/v2.php/apps/spreed/api/v1/rooms

Инструменты только читают сообщения — маркеры прочтения НЕ устанавливаются
(setReadMarker=0, markNotificationsAsRead=0, noStatusUpdate=1).
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Optional

import httpx

BASE = "/ocs/v2.php/apps/spreed/api/v1"


def _headers() -> dict:
    return {
        "OCS-APIRequest": "true",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }


class RoomNotFoundError(RuntimeError):
    """Комната не найдена по указанному идентификатору/названию."""


class AmbiguousRoomError(RuntimeError):
    """Найдено несколько комнат, подходящих под запрос."""

    def __init__(self, candidates: list[dict]):
        self.candidates = candidates
        names = ", ".join(str(r.get("title") or r.get("token")) for r in candidates)
        super().__init__(
            f"Найдено несколько комнат: {names}. "
            "Укажите более точное название или токен (id) комнаты."
        )


def _client_get(url: str, path: str, auth: tuple, params: dict | None = None) -> dict:
    with httpx.Client(timeout=30.0, follow_redirects=True) as client:
        resp = client.get(
            f"{url}{path}",
            params=params,
            headers=_headers(),
            auth=httpx.BasicAuth(auth[0], auth[1]),
        )
        resp.raise_for_status()
        try:
            return resp.json()
        except Exception:
            return {"ocs": {"data": None}}


def list_rooms(base_url: str, auth: tuple) -> list[dict]:
    """Список комнат, в которых пользователь состоит (пусто, если не поддерживает сервер)."""
    try:
        data = _client_get(base_url, f"{BASE}/rooms", auth, params={"format": "json"})
    except Exception:
        return []  # старый сервер без списка комнат — не фатальная ошибка
    rooms = data.get("ocs", {}).get("data") or []
    if isinstance(rooms, dict):
        rooms = rooms.get("rooms") or []
    if not isinstance(rooms, list):
        return []
    return [r for r in rooms if isinstance(r, dict)]


def resolve_room(base_url: str, auth: tuple, ref: str) -> tuple[str, str]:
    """Привязывает идентификатор/название к (room_token, room_title).

    Порядок поиска: точное совпадение токена → точное совпадение id →
    точное совпадение названия (без учёта регистра) → подстрочное совпадение
    названия. Если список комнат недоступен или совпадений нет — ref
    возвращается как токен (неявное совпадение).
    Например: 'Dev' → токен/название; 'abc123def' → токен.
    """
    ref = (ref or "").strip()
    if not ref:
        raise RoomNotFoundError("Укажите идентификатор или название чата.")

    rooms = list_rooms(base_url, auth)
    ref_lower = ref.lower()

    if rooms:
        for r in rooms:
            if str(r.get("token") or "") == ref:
                return str(r.get("token")), str(r.get("title") or ref)
        for r in rooms:
            if str(r.get("id") or "") == ref:
                return str(r.get("token")), str(r.get("title") or ref)
        for r in rooms:
            if str(r.get("title") or "").strip().lower() == ref_lower:
                return str(r.get("token")), str(r.get("title") or ref)
        candidates = [r for r in rooms if ref_lower in str(r.get("title") or "").strip().lower()]
        if len(candidates) == 1:
            return str(candidates[0].get("token")), str(candidates[0].get("title") or ref)
        if len(candidates) > 1:
            raise AmbiguousRoomError(candidates)

    # Список комнат пуст или ref не найден — вернём как токен,
    # чтобы пользователь мог указать точный токен.
    return ref, ref


def fetch_messages(base_url: str, auth: tuple, token: str, limit: int = 200) -> list[dict]:
    """Загружает последние сообщения комнаты (внутри периода фильтрует вызывающий код)."""
    try:
        data = _client_get(
            base_url,
            f"{BASE}/chat/{token}",
            auth,
            params={
                "lookIntoFuture": 0,
                "limit": min(max(limit, 1), 200),
                "setReadMarker": 0,
                "markNotificationsAsRead": 0,
                "noStatusUpdate": 1,
            },
        )
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise RoomNotFoundError(
                f"Чат «{token}» не найден (404) или нет доступа к нему."
            )
        raise
    raw = data.get("ocs", {}).get("data")
    if not isinstance(raw, list):
        return []

    messages = []
    for m in raw:
        if not isinstance(m, dict):
            continue
        ts = m.get("timestamp") or 0
        try:
            ts = int(ts)
        except (TypeError, ValueError):
            ts = 0
        messages.append({
            "id": m.get("id"),
            "timestamp": ts,
            "datetime": datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S") if ts else None,
            "actor_type": m.get("actorType") or "unknown",
            "actor_id": m.get("actorId") or "",
            "actor_display_name": m.get("actorDisplayName") or m.get("actorId") or "",
            "message": m.get("message") or "",
            "system_message": m.get("systemMessage") or "",
            "message_type": m.get("messageType") or "comment",
        })
    messages.sort(key=lambda m: m["timestamp"])
    return messages


def send_message(base_url: str, auth: tuple, token: str, message: str, silent: bool = False) -> tuple[bool, Optional[int], str]:
    """Отправляет сообщение в чат. Возвращает (ok, message_id, error_text)."""
    url = f"{base_url}{BASE}/chat/{token}"
    payload = {"message": message}
    if silent:
        payload["silent"] = 1
    try:
        with httpx.Client(timeout=30.0, follow_redirects=True) as client:
            resp = client.post(
                url,
                json=payload,
                headers=_headers(),
                auth=httpx.BasicAuth(auth[0], auth[1]),
            )
            if resp.status_code in (200, 201):
                try:
                    data = resp.json()
                    msg_id = data.get("ocs", {}).get("data", {}).get("id")
                except Exception:
                    msg_id = None
                return True, msg_id, ""
            return False, None, f"{resp.status_code} {resp.text[:200]}"
    except Exception as e:
        return False, None, str(e)
