"""MCP-клиент для работы с YouTrack.

Подключение к MCP-серверу @antikirra/youtrack-mcp (тот же, что используется в
конфигурации pi, см. ~/.pi/agent/extensions/mcp/config.json):

    command: npx
    args:    -y @antikirra/youtrack-mcp
    env:     YOUTRACK_BASE_URL, YOUTRACK_TOKEN, ...

Все чтения идут через MCP-протокол по stdio. Пишущие операции
(добавление комментария, смена статуса) MCP-сервер не поддерживает —
для них используется REST API (см. rest.py).

Клиент живёт в отдельном фоновом потоке с собственным asyncio-циклом,
поэтому один процесс обслуживает несколько вызовов без повторного старта сервера.
"""

import asyncio
import atexit
import json
import os
import threading

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from youtrack_tools.config import get_youtrack_config

MCP_SERVER_COMMAND = "npx"
MCP_SERVER_ARGS = ["-y", "@antikirra/youtrack-mcp"]


class McpConnectionError(RuntimeError):
    """Не удалось поднять/подключиться к MCP-серверу YouTrack."""


class McpToolError(RuntimeError):
    """MCP-сервер вернул ошибку при выполнении инструмента."""


def _result_text(result) -> str:
    parts = []
    for item in getattr(result, "content", None) or []:
        text = getattr(item, "text", None)
        if text:
            parts.append(text)
    return "\n".join(parts)


def _parse_result(result):
    if getattr(result, "isError", False):
        text = _result_text(result)
        raise McpToolError(text or "MCP tool failed")
    text = _result_text(result)
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


class YoutrackMcpClient:
    """Синхронная обертка над MCP-подключением к YouTrack."""

    def __init__(self, base_url=None, token=None, *, timeout=180.0):
        if base_url is None or token is None:
            base_url, token = get_youtrack_config()
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self._loop = None
        self._thread = None
        self._session = None
        self._stdio_cm = None
        self._session_cm = None
        self._lock = threading.Lock()

    # ── lifecycle ────────────────────────────────────────────────────────

    def _ensure_loop(self):
        if self._loop is not None:
            return
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target=self._loop.run_forever, daemon=True, name="youtrack-mcp"
        )
        self._thread.start()

    async def _async_close_all(self):
        try:
            if self._session_cm is not None:
                await self._session_cm.__aexit__(None, None, None)
        finally:
            if self._stdio_cm is not None:
                await self._stdio_cm.__aexit__(None, None, None)
        self._session = None
        self._stdio_cm = None
        self._session_cm = None

    async def _async_close_quietly(self):
        try:
            if self._session is not None:
                await self._async_close_all()
        except Exception:
            pass

    def close(self):
        if not self._lock.acquire(timeout=10):
            # вызов ещё выполняется — просто не закрываем, зависать не будем
            return
        try:
            if self._loop is None:
                return
            try:
                if self._session is not None:
                    fut = asyncio.run_coroutine_threadsafe(
                        self._async_close_quietly(), self._loop
                    )
                    try:
                        fut.result(timeout=30)
                    except Exception:
                        pass
            finally:
                self._loop.call_soon_threadsafe(self._loop.stop)
                if self._thread is not None:
                    self._thread.join(timeout=5)
                self._loop = None
                self._thread = None
                self._session = None
                self._stdio_cm = None
                self._session_cm = None
        finally:
            self._lock.release()

    # ── async internals (run inside the dedicated loop) ──────────────────

    async def _async_get_session(self):
        if self._session is not None:
            return self._session
        env = {
            **os.environ,
            "YOUTRACK_BASE_URL": self.base_url,
            "YOUTRACK_TOKEN": self.token,
        }
        self._stdio_cm = stdio_client(
            StdioServerParameters(
                command=MCP_SERVER_COMMAND,
                args=MCP_SERVER_ARGS,
                env=env,
            )
        )
        try:
            read, write = await self._stdio_cm.__aenter__()
        except Exception as exc:
            raise McpConnectionError(
                "Не удалось запустить MCP-сервер YouTrack "
                f"(npx -y @antikirra/youtrack-mcp): {exc}"
            ) from exc
        self._session_cm = ClientSession(read, write)
        try:
            self._session = await self._session_cm.__aenter__()
            await self._session.initialize()
        except Exception as exc:
            # keep the process from lingering
            try:
                await self._session_cm.__aexit__(None, None, None)
            except Exception:
                pass
            try:
                await self._stdio_cm.__aexit__(None, None, None)
            except Exception:
                pass
            self._session = None
            self._stdio_cm = None
            self._session_cm = None
            raise McpConnectionError(
                f"MCP-сервер YouTrack отклонил подключение: {exc}"
            ) from exc
        return self._session

    async def _async_call(self, tool, arguments):
        session = await self._async_get_session()
        result = await asyncio.wait_for(
            session.call_tool(tool, arguments), timeout=self.timeout
        )
        return _parse_result(result)

    # ── public sync API ──────────────────────────────────────────────────

    def call(self, tool, arguments=None):
        """Вызвать MCP-инструмент и вернуть его результат как Python-объект.

        Ошибки MCP-сервера поднимаются как McpToolError, проблемы подключения —
        как McpConnectionError.
        """
        arguments = arguments or {}
        with self._lock:
            self._ensure_loop()
            future = asyncio.run_coroutine_threadsafe(
                self._async_call(tool, arguments), self._loop
            )
            try:
                return future.result(timeout=self.timeout + 60)
            except McpToolError:
                # ошибка инструмента — не трогаем сессию
                raise
            except McpConnectionError:
                self._reset_session()
                raise
            except Exception as exc:
                self._reset_session()
                raise McpConnectionError(f"Ошибка вызова MCP-инструмента {tool!r}: {exc}") from exc

    def _reset_session(self):
        # связь сломана — следующий вызов создаст новый сервер
        if self._loop is None:
            return
        try:
            fut = asyncio.run_coroutine_threadsafe(self._async_close_quietly(), self._loop)
            fut.result(timeout=10)
        except Exception:
            pass
        self._session = None
        self._stdio_cm = None
        self._session_cm = None


_default_client = None
_default_client_lock = threading.Lock()


def get_mcp_client() -> YoutrackMcpClient:
    """Возвращает общий клиент, созданный лениво из .env."""
    global _default_client
    if _default_client is None:
        with _default_client_lock:
            if _default_client is None:
                _default_client = YoutrackMcpClient()
                atexit.register(_default_client.close)
    return _default_client
