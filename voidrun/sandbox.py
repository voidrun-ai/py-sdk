from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, List, Optional, Union

import httpx

from .api_client import ApiClient, Configuration
from .api_client.api.execution_api import ExecutionApi
from .api_client.models.exec_request import ExecRequest
from .api_client.models.exec_response_data import ExecResponseData
from .api_client.models.sandbox import Sandbox as SandboxModel
from .commands import Commands
from .fs import FS
from .interpreter import CodeExecutionResult, CodeInterpreter
from .node_url import node_api_base_url
from .pty import PTY
from .response import VoidRunResponse


def fleet_api_client(client: Any) -> Any:
    if hasattr(client, "_api_client"):
        return client._api_client
    return client._sync_client._api_client


def api_client_for_node(client: Any, node_id: Optional[str] = None) -> Any:
    fleet = fleet_api_client(client)
    cfg = getattr(fleet, "configuration", None)
    host = getattr(cfg, "host", None)
    if not isinstance(host, str):
        return fleet
    next_host = node_api_base_url(host, node_id)
    if next_host == host:
        return fleet
    pinned_cfg = Configuration(
        host=next_host,
        api_key=dict(cfg.api_key) if cfg.api_key else None,
        api_key_prefix=dict(cfg.api_key_prefix) if cfg.api_key_prefix else None,
        username=cfg.username,
        password=cfg.password,
        access_token=cfg.access_token,
        ssl_ca_cert=cfg.ssl_ca_cert,
        retries=cfg.retries,
        ca_cert_data=cfg.ca_cert_data,
        cert_file=cfg.cert_file,
        key_file=cfg.key_file,
        verify_ssl=cfg.verify_ssl,
        assert_hostname=cfg.assert_hostname,
        tls_server_name=cfg.tls_server_name,
        proxy=cfg.proxy,
        no_proxy=cfg.no_proxy,
        proxy_headers=dict(cfg.proxy_headers) if cfg.proxy_headers else None,
    )
    api = ApiClient(pinned_cfg)
    for name, value in getattr(fleet, "default_headers", {}).items():
        api.set_default_header(name, value)
    return api


@dataclass
class SandboxPublicURL:
    """One published sandbox port and its public URL."""

    port: int
    url: str


class Sandbox:
    def __init__(self, client: Any, model: SandboxModel):
        self._client = client
        self._model = model
        self._api_client = api_client_for_node(client, model.node_id)
        self._exec_api = ExecutionApi(self._api_client)

        self.id = model.id
        self.name = model.name
        self.cpu = model.cpu
        self.mem_mb = model.mem_mb
        self.org_id = model.org_id
        self.status = model.status
        self.env_vars = model.env_vars
        self.created_at = model.created_at
        self.created_by = model.created_by
        self.region = model.region
        self.node_id = model.node_id
        self.auto_sleep = model.auto_sleep
        self.image = model.image
        self.disk_mb = model.disk_mb
        self.labels = model.labels
        self.publish_ports = model.publish_ports
        self.ports = model.publish_ports

        self.fs = FS(self)
        self.pty = PTY(self)
        self.interpreter = CodeInterpreter(self)
        self.commands = Commands(self)

    def __repr__(self):
        return f"<Sandbox id={self.id} name={self.name} status={self.status}>"

    # Context Manager Support (Sync)
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            self.remove()
        except Exception:
            pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        try:
            await self.remove_async()
        except Exception:
            pass

    def info(self) -> Sandbox:
        """Same as ts-sdk `sandbox.info()` (returns this sandbox)."""
        return self

    def remove(self) -> None:
        """Aligned with ts-sdk `sandbox.remove()`."""
        self._sandboxes_api().delete_sandbox_with_http_info(id=self.id)

    def delete(self) -> None:
        """Deprecated alias for `remove()`."""
        self.remove()

    async def remove_async(self) -> None:
        if hasattr(self._client, "_run_async"):
            api = self._sandboxes_api()
            await self._client._run_async(
                api.delete_sandbox_with_http_info, id=self.id
            )
        else:
            self.remove()

    async def delete_async(self) -> None:
        await self.remove_async()

    def _sandboxes_api(self):
        from .api_client.api.sandboxes_api import SandboxesApi

        return SandboxesApi(self._api_client)

    def start(self):
        """Start a stopped/error sandbox (`POST …/start`)."""
        response = self._sandboxes_api().start_sandbox_with_http_info(id=self.id)
        return VoidRunResponse(response.data, response)

    async def start_async(self):
        """Start a stopped/error sandbox (Async)."""
        if hasattr(self._client, "_run_async"):
            api = self._sandboxes_api()
            response = await self._client._run_async(
                api.start_sandbox_with_http_info, id=self.id
            )
            return VoidRunResponse(response.data, response)
        return self.start()

    def sleep(self):
        """Snapshot a running sandbox (`POST …/sleep`)."""
        response = self._sandboxes_api().sleep_sandbox_with_http_info(id=self.id)
        return VoidRunResponse(response.data, response)

    async def sleep_async(self):
        if hasattr(self._client, "_run_async"):
            api = self._sandboxes_api()
            response = await self._client._run_async(
                api.sleep_sandbox_with_http_info, id=self.id
            )
            return VoidRunResponse(response.data, response)
        return self.sleep()

    def wake(self):
        """Restore a snapshotted sandbox (`POST …/wake`)."""
        response = self._sandboxes_api().wake_sandbox_with_http_info(id=self.id)
        return VoidRunResponse(response.data, response)

    def update(self, *, auto_sleep: Optional[bool] = None):
        """Patch mutable fields (`PATCH …/sandboxes/{id}`). Currently `auto_sleep` only."""
        from .api_client.models.update_sandbox_request import UpdateSandboxRequest

        req = UpdateSandboxRequest(auto_sleep=auto_sleep)
        response = self._sandboxes_api().update_sandbox_with_http_info(
            id=self.id, update_sandbox_request=req
        )
        data = getattr(response.data, "data", None)
        if data is not None and getattr(data, "auto_sleep", None) is not None:
            self.auto_sleep = data.auto_sleep
        return VoidRunResponse(response.data, response)

    async def update_async(self, *, auto_sleep: Optional[bool] = None):
        if hasattr(self._client, "_run_async"):
            from .api_client.models.update_sandbox_request import UpdateSandboxRequest

            api = self._sandboxes_api()
            req = UpdateSandboxRequest(auto_sleep=auto_sleep)
            response = await self._client._run_async(
                api.update_sandbox_with_http_info,
                id=self.id,
                update_sandbox_request=req,
            )
            data = getattr(response.data, "data", None)
            if data is not None and getattr(data, "auto_sleep", None) is not None:
                self.auto_sleep = data.auto_sleep
            return VoidRunResponse(response.data, response)
        return self.update(auto_sleep=auto_sleep)

    async def wake_async(self):
        if hasattr(self._client, "_run_async"):
            api = self._sandboxes_api()
            response = await self._client._run_async(
                api.wake_sandbox_with_http_info, id=self.id
            )
            return VoidRunResponse(response.data, response)
        return self.wake()

    def stop(self):
        """Alias of `sleep()` (OpenAPI has no `/stop`)."""
        return self.sleep()

    async def stop_async(self):
        return await self.sleep_async()

    def pause(self):
        """Alias of `sleep()`."""
        return self.sleep()

    async def pause_async(self):
        return await self.sleep_async()

    def resume(self):
        """Alias of `wake()`."""
        return self.wake()

    async def resume_async(self):
        return await self.wake_async()

    def exec(
        self,
        command_or_request: Union[str, ExecRequest, None] = None,
        *,
        command: Optional[str] = None,
        args: Optional[List[str]] = None,
        timeout: int = 30,
        env: Any = None,
        cwd: Any = None,
    ) -> VoidRunResponse[ExecResponseData]:
        """Exec: pass a string command or an `ExecRequest` (ts-sdk style).

        Synchronous only (waits for the command). There is no ``background`` field on ``ExecRequest``;
        use ``sandbox.commands.run`` for detached processes and PIDs.

        Returns ``VoidRunResponse`` whose ``.data`` is ``ExecResponseData`` (stdout/stderr/exit_code),
        not the outer ``ExecResponse`` envelope, so use ``result.data.stdout`` not ``result.data.data.stdout``.
        """
        if isinstance(command_or_request, ExecRequest):
            req = command_or_request
        else:
            cmd = command if command is not None else command_or_request
            if not cmd:
                raise ValueError("command is required")
            req = ExecRequest(command=cmd, args=args, timeout=timeout, env=env, cwd=cwd)
        response = self._exec_api.exec_command_with_http_info(
            id=self.id,
            exec_request=req,
        )
        body = response.data
        inner = body.data if body is not None else None
        if inner is None:
            inner = ExecResponseData()
        return VoidRunResponse(inner, response)

    async def exec_async(
        self,
        command_or_request: Union[str, ExecRequest, None] = None,
        *,
        command: Optional[str] = None,
        args: Optional[List[str]] = None,
        timeout: int = 30,
        env: Any = None,
        cwd: Any = None,
    ) -> VoidRunResponse[ExecResponseData]:
        from .client import AsyncVoidRun

        if not isinstance(self._client, AsyncVoidRun):
            raise TypeError("exec_async requires AsyncVoidRun")
        return await self._client._run_async(
            self.exec,
            command_or_request,
            command=command,
            args=args,
            timeout=timeout,
            env=env,
            cwd=cwd,
        )

    def exec_stream(self, command: str, timeout: int = 30, env: Any = None, cwd: Any = None,
                    on_stdout=None, on_stderr=None, on_exit=None, on_error=None,
                    args: Optional[List[str]] = None) -> None:
        base_url = self._exec_api.api_client.configuration.host.rstrip("/")
        url = f"{base_url}/sandboxes/{self.id}/exec-stream"
        headers = {"Accept": "text/event-stream", "Content-Type": "application/json"}
        api_key = self._exec_api.api_client.configuration.get_api_key_with_prefix("ApiKeyAuth")
        if api_key:
            headers["X-API-Key"] = api_key

        payload: dict[str, Any] = {
            "command": command,
            "timeout": timeout,
            "env": env,
            "cwd": cwd,
        }
        if args is not None:
            payload["args"] = args

        try:
            with httpx.Client(timeout=None, verify=self._httpx_verify()) as client:
                with client.stream("POST", url, headers=headers, json=payload) as resp:
                    resp.raise_for_status()
                    event = None
                    data_lines = []
                    for line in resp.iter_lines():
                        if line == "":
                            if data_lines:
                                data = "\n".join(data_lines)
                                if event == "stdout" and on_stdout:
                                    on_stdout(data)
                                elif event == "stderr" and on_stderr:
                                    on_stderr(data)
                                elif event == "exit" and on_exit:
                                    try:
                                        on_exit(json.loads(data))
                                    except Exception as exc:
                                        if on_error:
                                            on_error(exc)
                                event = None
                                data_lines = []
                            continue
                        if line.startswith("event:"):
                            event = line[6:].strip()
                        elif line.startswith("data:"):
                            chunk = line[5:]
                            if chunk.startswith(" "):
                                chunk = chunk[1:]
                            data_lines.append(chunk.rstrip("\r\n"))
        except Exception as exc:
            if on_error:
                on_error(exc)
            else:
                raise

    async def exec_stream_async(
        self,
        command: str,
        timeout: int = 30,
        env: Any = None,
        cwd: Any = None,
        on_stdout=None,
        on_stderr=None,
        on_exit=None,
        on_error=None,
        args: Optional[List[str]] = None,
    ) -> None:
        from .client import AsyncVoidRun

        if not isinstance(self._client, AsyncVoidRun):
            raise TypeError("exec_stream_async requires AsyncVoidRun")
        return await self._client._run_async(
            self.exec_stream,
            command,
            timeout=timeout,
            env=env,
            cwd=cwd,
            on_stdout=on_stdout,
            on_stderr=on_stderr,
            on_exit=on_exit,
            on_error=on_error,
            args=args,
        )

    def run_code(
        self,
        code: str,
        language: str = "python",
        timeout: int = 60,
        **kwargs: Any,
    ) -> CodeExecutionResult:
        """Aligned with ts-sdk `sandbox.runCode` (returns result, not HTTP wrapper)."""
        return self.interpreter.run(
            code,
            language=language,
            timeout=timeout,
            **kwargs,
        )

    async def run_code_async(
        self,
        code: str,
        language: str = "python",
        timeout: int = 60,
        **kwargs: Any,
    ) -> CodeExecutionResult:
        return await self.interpreter.run_async(
            code,
            language=language,
            timeout=timeout,
            **kwargs,
        )

    def _httpx_verify(self) -> Any:
        """TLS verification setting shared with the generated api client.

        httpx calls are made directly (not through ``urllib3``), so
        ``Configuration.verify_ssl`` must be honoured explicitly here.
        """
        cfg = getattr(self._api_client, "configuration", None)
        return True if cfg is None else cfg.verify_ssl

    def _public_urls_request(self) -> tuple[str, dict]:
        """URL + auth headers for the public-urls endpoint (shared by sync/async)."""
        cfg = self._exec_api.api_client.configuration
        url = f"{cfg.host.rstrip('/')}/sandboxes/{self.id}/public-urls"
        headers = {"Accept": "application/json"}
        api_key = cfg.get_api_key_with_prefix("ApiKeyAuth")
        if api_key:
            headers["X-API-Key"] = api_key
        return url, headers

    def update_publish_ports(
        self, publish_ports: List[int], timeout: float = 15.0
    ) -> None:
        """Replace guest ports published through the public gateway."""
        cfg = self._exec_api.api_client.configuration
        url = f"{cfg.host.rstrip('/')}/sandboxes/{self.id}/publish-ports"
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        api_key = cfg.get_api_key_with_prefix("ApiKeyAuth")
        if api_key:
            headers["X-API-Key"] = api_key
        with httpx.Client(timeout=timeout, verify=self._httpx_verify()) as client:
            resp = client.patch(url, headers=headers, json={"publishPorts": publish_ports})
            resp.raise_for_status()
        self.publish_ports = list(publish_ports)
        self.ports = list(publish_ports)

    async def update_publish_ports_async(
        self, publish_ports: List[int], timeout: float = 15.0
    ) -> None:
        cfg = self._exec_api.api_client.configuration
        url = f"{cfg.host.rstrip('/')}/sandboxes/{self.id}/publish-ports"
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        api_key = cfg.get_api_key_with_prefix("ApiKeyAuth")
        if api_key:
            headers["X-API-Key"] = api_key
        async with httpx.AsyncClient(timeout=timeout, verify=self._httpx_verify()) as client:
            resp = await client.patch(url, headers=headers, json={"publishPorts": publish_ports})
            resp.raise_for_status()
        self.publish_ports = list(publish_ports)
        self.ports = list(publish_ports)

    def add_publish_port(self, port: int, timeout: float = 15.0) -> None:
        """Publish an additional guest port through the public gateway."""
        if not isinstance(port, int) or isinstance(port, bool) or port < 1 or port > 65535:
            raise ValueError(f"publish port out of range 1-65535: {port}")
        current = list(self.publish_ports or [])
        if port in current:
            return
        self.update_publish_ports([*current, port], timeout=timeout)

    async def add_publish_port_async(self, port: int, timeout: float = 15.0) -> None:
        if not isinstance(port, int) or isinstance(port, bool) or port < 1 or port > 65535:
            raise ValueError(f"publish port out of range 1-65535: {port}")
        current = list(self.publish_ports or [])
        if port in current:
            return
        await self.update_publish_ports_async([*current, port], timeout=timeout)

    def remove_publish_port(self, port: int, timeout: float = 15.0) -> None:
        """Unpublish a guest port from the public gateway."""
        current = list(self.publish_ports or [])
        self.update_publish_ports([p for p in current if p != port], timeout=timeout)

    async def remove_publish_port_async(self, port: int, timeout: float = 15.0) -> None:
        current = list(self.publish_ports or [])
        await self.update_publish_ports_async([p for p in current if p != port], timeout=timeout)

    def get_public_urls(self, timeout: float = 15.0) -> List[SandboxPublicURL]:
        """Public URLs for every port this sandbox publishes. Raises on HTTP >= 400."""
        url, headers = self._public_urls_request()
        with httpx.Client(timeout=timeout, verify=self._httpx_verify()) as client:
            resp = client.get(url, headers=headers)
            resp.raise_for_status()
            return _parse_public_urls(resp.json())

    async def get_public_urls_async(
        self, timeout: float = 15.0
    ) -> List[SandboxPublicURL]:
        url, headers = self._public_urls_request()
        async with httpx.AsyncClient(timeout=timeout, verify=self._httpx_verify()) as client:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
            return _parse_public_urls(resp.json())

    def get_public_url(self, port: int, timeout: float = 15.0) -> Optional[SandboxPublicURL]:
        """Public URL for one published port, or ``None`` if not published."""
        for entry in self.get_public_urls(timeout=timeout):
            if entry.port == port:
                return entry
        return None

    async def get_public_url_async(
        self, port: int, timeout: float = 15.0
    ) -> Optional[SandboxPublicURL]:
        for entry in await self.get_public_urls_async(timeout=timeout):
            if entry.port == port:
                return entry
        return None


def _parse_public_urls(body: Any) -> List[SandboxPublicURL]:
    data = body.get("data") if isinstance(body, dict) else None
    if not isinstance(data, list):
        return []
    out: List[SandboxPublicURL] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        raw_port = item.get("port")
        try:
            port = int(raw_port) if isinstance(raw_port, (int, str)) else -1
        except (TypeError, ValueError):
            continue
        if not (1 <= port <= 65535):
            continue
        url = item.get("url")
        if not isinstance(url, str) or not url:
            continue
        out.append(SandboxPublicURL(port=port, url=url))
    return out
