"""Create passes publishPorts through in the wire shape; Sandbox exposes it."""

import pytest
from unittest.mock import MagicMock, patch

from voidrun.api_client.models.sandbox import Sandbox as SandboxModel
from voidrun.client import (
    VoidRun,
    _build_create_sandbox_request,
    _normalize_publish_ports,
)
from voidrun.sandbox import Sandbox

LEGACY = [{"protocol": "http", "port": 8080}, {"protocol": "tcp", "port": 3000}]


def _builder_kwargs(**overrides):
    base = dict(
        name="n", image=None, cpu=1, mem_mb=1024, org_id=None, user_id=None,
        sync=True, env_vars=None, auto_sleep=None, region=None, labels=None,
    )
    base.update(overrides)
    return base


def test_build_request_serializes_publish_ports():
    req = _build_create_sandbox_request(**_builder_kwargs(publish_ports=[8080, 3000]))
    assert req.publish_ports == [8080, 3000]
    assert req.to_dict()["publishPorts"] == [8080, 3000]


def test_normalize_accepts_ints():
    assert _normalize_publish_ports([8080, 3000]) == [8080, 3000]


def test_normalize_accepts_legacy_port_objects():
    assert _normalize_publish_ports(LEGACY) == [8080, 3000]


def test_normalize_dedupes_and_preserves_order():
    assert _normalize_publish_ports([3000, 8080, 3000]) == [3000, 8080]


def test_normalize_none_stays_none():
    assert _normalize_publish_ports(None) is None


@pytest.mark.parametrize("bad", [[0], [65536], [-1], ["abc"]])
def test_normalize_rejects_invalid(bad):
    with pytest.raises(ValueError):
        _normalize_publish_ports(bad)


def test_create_sandbox_forwards_publish_ports():
    vr = VoidRun.__new__(VoidRun)
    vr.org_id = None
    vr._sandboxes_api = MagicMock()
    model = SandboxModel(
        id="s1", name="n", cpu=1, mem_mb=1024, org_id="o", status="running"
    )
    vr._sandboxes_api.create_sandbox_with_http_info.return_value = MagicMock(
        data=MagicMock(data=model),
    )
    with patch("voidrun.sandbox.Sandbox"):
        vr.create_sandbox(name="n", cpu=1, mem_mb=1024, publish_ports=[8080])
    req = vr._sandboxes_api.create_sandbox_with_http_info.call_args.kwargs[
        "create_sandbox_request"
    ]
    assert req.publish_ports == [8080]


def test_create_sandbox_still_accepts_legacy_ports_kwarg():
    vr = VoidRun.__new__(VoidRun)
    vr.org_id = None
    vr._sandboxes_api = MagicMock()
    model = SandboxModel(
        id="s1", name="n", cpu=1, mem_mb=1024, org_id="o", status="running"
    )
    vr._sandboxes_api.create_sandbox_with_http_info.return_value = MagicMock(
        data=MagicMock(data=model),
    )
    with patch("voidrun.sandbox.Sandbox"):
        vr.create_sandbox(name="n", cpu=1, mem_mb=1024, ports=LEGACY)
    req = vr._sandboxes_api.create_sandbox_with_http_info.call_args.kwargs[
        "create_sandbox_request"
    ]
    assert req.publish_ports == [8080, 3000]


def test_sandbox_exposes_publish_ports():
    model = SandboxModel(
        id="s1", name="n", cpu=1, mem_mb=1024, org_id="o", status="running",
        publishPorts=[8080, 3000],
    )
    sb = Sandbox(MagicMock(_api_client=MagicMock()), model)
    assert sb.publish_ports == [8080, 3000]
    assert sb.ports == [8080, 3000]
