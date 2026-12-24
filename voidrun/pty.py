from typing import Any, List, Optional, Callable
import asyncio
import re
import ssl
from urllib.parse import quote, urlparse, urlunparse
import websockets
from .api_client.api.execution_api import ExecutionApi
from .response import VoidRunResponse

class PTY:
    def __init__(self, sandbox: Any):
        self._sandbox = sandbox
        self._client = sandbox._client
        self._api = ExecutionApi(sandbox._api_client)
        self._sandbox_id = sandbox.id

    def list(self) -> VoidRunResponse[List[Any]]:
        response = self._api.list_pty_sessions_with_http_info(
            id=self._sandbox_id
        )
        return VoidRunResponse(response.data.data if response.data else [], response)

    async def list_async(self) -> VoidRunResponse[List[Any]]:
        from .client import AsyncVoidRun
        if isinstance(self._client, AsyncVoidRun):
             return await self._client._run_async(self.list)
        raise TypeError("list_async requires AsyncVoidRun")

    def create_session(self, cols: int = 80, rows: int = 24) -> VoidRunResponse[Any]:
        from .api_client.models.create_pty_session_request import CreatePTYSessionRequest
        req = CreatePTYSessionRequest(cols=cols, rows=rows)
        response = self._api.create_pty_session_with_http_info(
            id=self._sandbox_id,
            create_pty_session_request=req
        )
        return VoidRunResponse(response.data, response)

    async def create_session_async(self, cols: int = 80, rows: int = 24) -> VoidRunResponse[Any]:
        from .client import AsyncVoidRun
        if isinstance(self._client, AsyncVoidRun):
             return await self._client._run_async(self.create_session, cols=cols, rows=rows)
        raise TypeError("create_session_async requires AsyncVoidRun")

    def delete_session(self, session_id: str) -> VoidRunResponse[Any]:
        response = self._api.delete_pty_session_with_http_info(
            id=self._sandbox_id,
            session_id=session_id
        )
        return VoidRunResponse(response.data, response)

    async def delete_session_async(self, session_id: str) -> VoidRunResponse[Any]:
        from .client import AsyncVoidRun
        if isinstance(self._client, AsyncVoidRun):
             return await self._client._run_async(self.delete_session, session_id=session_id)
        raise TypeError("delete_session_async requires AsyncVoidRun")

    async def connect(self, session_id: Optional[str] = None,
                      on_data: Optional[Callable[[str], None]] = None,
                      on_close: Optional[Callable[[], None]] = None,
                      on_error: Optional[Callable[[Exception], None]] = None) -> "PtySession":
        cfg = self._api.api_client.configuration
        session = PtySession(
            base_url=cfg.host,
            sandbox_id=self._sandbox_id,
            api_key=cfg.get_api_key_with_prefix("ApiKeyAuth"),
            session_id=session_id,
            on_data=on_data,
            on_close=on_close,
            on_error=on_error,
            exec_api=self._api,
            verify_ssl=getattr(cfg, "verify_ssl", True),
        )
        await session.connect()
        return session


class PtySession:
    def __init__(self, base_url: str, sandbox_id: str, api_key: Optional[str], session_id: Optional[str],
                 on_data: Optional[Callable[[str], None]],
                 on_close: Optional[Callable[[], None]],
                 on_error: Optional[Callable[[Exception], None]],
                 exec_api: ExecutionApi,
                 verify_ssl: bool = True):
        self._base_url = base_url
        self._sandbox_id = sandbox_id
        self._api_key = api_key
        self._session_id = session_id
        self._on_data = on_data
        self._on_close = on_close
        self._on_error = on_error
        self._ws = None
        self._task = None
        self._exec_api = exec_api
        self._verify_ssl = verify_ssl

    async def connect(self) -> None:
        ws_url = self._build_ws_url()
        ssl_ctx = None
        if ws_url.startswith("wss://") and not self._verify_ssl:
            ssl_ctx = ssl.create_default_context()
            ssl_ctx.check_hostname = False
            ssl_ctx.verify_mode = ssl.CERT_NONE
        self._ws = await websockets.connect(ws_url, ssl=ssl_ctx)
        self._task = asyncio.create_task(self._listen())
        await asyncio.sleep(0.5)

    async def _listen(self) -> None:
        try:
            async for message in self._ws:
                if isinstance(message, (bytes, bytearray)):
                    text = message.decode("utf-8", errors="ignore")
                else:
                    text = str(message)
                if self._on_data:
                    self._on_data(text)
        except Exception as exc:
            if self._on_error:
                self._on_error(exc)
        finally:
            if self._on_close:
                self._on_close()

    def send_input(self, data: str) -> None:
        if not self._ws:
            raise RuntimeError("PTY socket is not open")
        asyncio.create_task(self._ws.send(data))

    async def run_command(self, command: str, timeout: int = 30000, prompt: Optional[str] = None) -> str:
        output = ""
        pattern = re.compile(r"[$#>] $") if prompt is None else None

        async def _wait_for_prompt():
            nonlocal output
            while True:
                if (pattern.search(output) if pattern is not None else prompt in output):
                    return output
                await asyncio.sleep(0.05)

        original_on_data = self._on_data

        def _capture(data: str):
            nonlocal output
            output += data
            if original_on_data:
                original_on_data(data)

        self._on_data = _capture
        try:
            await self._ws.send(command if command.endswith("\n") else command + "\n")
            return await asyncio.wait_for(_wait_for_prompt(), timeout=timeout / 1000)
        finally:
            self._on_data = original_on_data

    async def resize(self, cols: int, rows: int) -> None:
        if not self._session_id:
            return
        from .api_client.models.resize_terminal_request import ResizeTerminalRequest
        req = ResizeTerminalRequest(cols=cols, rows=rows)
        await asyncio.to_thread(
            self._exec_api.resize_terminal_with_http_info,
            id=self._sandbox_id,
            session_id=self._session_id,
            resize_terminal_request=req,
        )

    async def close(self) -> None:
        if self._ws:
            await self._ws.close()
            self._ws = None

    def _build_ws_url(self) -> str:
        parsed = urlparse(self._base_url)
        scheme = "wss" if parsed.scheme == "https" else "ws"
        if self._session_id:
            path = f"{parsed.path}/sandboxes/{self._sandbox_id}/pty/sessions/{self._session_id}"
        else:
            path = f"{parsed.path}/sandboxes/{self._sandbox_id}/pty"
        query = f"apiKey={quote(self._api_key, safe='')}" if self._api_key else ""
        return urlunparse((scheme, parsed.netloc, path, "", query, ""))
