"""Unit tests for sandbox publish port mutations (sync + async)."""

import asyncio
from unittest.mock import MagicMock, patch

import httpx
import pytest

from voidrun.api_client.models.sandbox import Sandbox as SandboxModel
from voidrun.sandbox import Sandbox


def _sandbox(ports=None) -> Sandbox:
    model = SandboxModel(
        id="65fabc1234567890abcdef12",
        name="n",
        cpu=1,
        mem_mb=1024,
        org_id="o",
        status="running",
        publishPorts=ports,
    )
    sb = Sandbox(MagicMock(_api_client=MagicMock()), model)
    cfg = sb._exec_api.api_client.configuration
    cfg.host = "https://api.example.com/api"
    cfg.get_api_key_with_prefix = MagicMock(return_value="test-api-key")
    return sb


def _mock_sync_patch(status_code: int = 200):
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = status_code
    resp.raise_for_status.return_value = None
    client = MagicMock()
    client.patch.return_value = resp
    ctx = MagicMock()
    ctx.__enter__.return_value = client
    ctx.__exit__.return_value = False
    return ctx, client


class _AsyncCtx:
    def __init__(self, client):
        self._client = client

    async def __aenter__(self):
        return self._client

    async def __aexit__(self, *_):
        return False


def _mock_async_patch(status_code: int = 200):
    calls = []
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = status_code
    resp.raise_for_status.return_value = None

    async def _patch(url, headers=None, json=None):
        calls.append((url, headers, json))
        return resp

    client = MagicMock()
    client.patch = _patch
    return _AsyncCtx(client), calls


def test_sync_update_add_remove_clear_ports():
    sb = _sandbox(ports=[8080])
    ctx, client = _mock_sync_patch()
    with patch("httpx.Client", return_value=ctx):
        sb.add_publish_port(3000)
        assert sb.publish_ports == [8080, 3000]
        assert sb.ports == [8080, 3000]

        sb.add_publish_port(3000)
        assert client.patch.call_count == 1

        sb.remove_publish_port(8080)
        assert sb.publish_ports == [3000]
        assert sb.ports == [3000]

        sb.update_publish_ports([])
        assert sb.publish_ports == []
        assert sb.ports == []


def test_add_publish_port_rejects_invalid_range():
    sb = _sandbox()
    with pytest.raises(ValueError):
        sb.add_publish_port(0)
    with pytest.raises(ValueError):
        sb.add_publish_port(70000)


def test_async_update_add_remove_clear_ports():
    async def _run():
        sb = _sandbox(ports=[8080])
        ctx, calls = _mock_async_patch()
        with patch("httpx.AsyncClient", return_value=ctx):
            await sb.add_publish_port_async(3000)
            assert sb.publish_ports == [8080, 3000]
            assert sb.ports == [8080, 3000]

            await sb.add_publish_port_async(8080)
            assert len(calls) == 1

            await sb.remove_publish_port_async(3000)
            assert sb.publish_ports == [8080]
            assert sb.ports == [8080]

            await sb.update_publish_ports_async([])
            assert sb.publish_ports == []
            assert sb.ports == []

    asyncio.run(_run())
