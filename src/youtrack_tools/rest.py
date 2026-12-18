"""REST-клиент YouTrack — только для операций записи.

MCP-сервер @antikirra/youtrack-mcp явно read-only (GET только), поэтому:
- добавление комментария — POST /api/issues/{issueId}/comments
- смена статуса (состояния) — PUT /api/issues/{issueId}

аутентификация тем же, что и MCP-сервер: Bearer-токен из YOUTRACK_TOKEN.
"""

import json
import urllib.error
import urllib.request


class YoutrackRestError(RuntimeError):
    """Ошибка операции записи через REST API YouTrack."""


def _api_url(base_url: str, path: str) -> str:
    return f"{base_url.rstrip('/')}/api{path}"


def _request(method, path, *, base_url, token, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        _api_url(base_url, path),
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8")
            if not raw:
                return None
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return raw
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = json.loads(exc.read().decode("utf-8")).get("error_description", "")
        except Exception:
            pass
        message = (
            f"YouTrack {method} {path} — HTTP {exc.code}"
            + (f": {detail}" if detail else "")
        )
        if exc.code == 403:
            message += (
                ". Доступ запрещён — проверьте, что токен YouTrack имеет права записи "
                "(комментарии, редактирование задач). MCP-сервер отдаёт только чтение."
            )
        raise YoutrackRestError(message) from exc
    except urllib.error.URLError as exc:
        raise YoutrackRestError(f"YouTrack {method} {path} — сеть недоступна: {exc.reason}") from exc


def add_comment(issue_id: str, text: str, *, base_url: str, token: str):
    """Добавляет комментарий к задаче. Возвращает созданный комментарий или ответ сервера."""
    text = (text or "").strip()
    if not text:
        raise YoutrackRestError("Текст комментария не может быть пустым.")
    return _request(
        "POST",
        f"/issues/{issue_id}/comments",
        base_url=base_url,
        token=token,
        body={"text": text},
    )


def set_issue_state(issue_id: str, state_id: str, *, base_url: str, token: str):
    """Меняет состояние (статус) задачи.

    Состояние задаётся своим id, например '76-213'.
    Снимок REST-политики: после смены состояние снова становится актуальным,
    а колонку доски, связанную с этим состоянием, занимает задача.
    """
    state_id = (state_id or "").strip()
    if not state_id:
        raise YoutrackRestError("Не указано состояние задачи.")
    return _request(
        "PUT",
        f"/issues/{issue_id}",
        base_url=base_url,
        token=token,
        body={"customFields": [{"name": "State", "value": {"id": state_id}}]},
    )
