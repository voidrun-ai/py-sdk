"""Build https://{nodeId}-{apiBaseDomain}[/api…] from the fleet base URL.

Mirrors ts-sdk `src/utils/nodeUrl.ts`.
"""

from __future__ import annotations

import ipaddress
import re
from typing import Optional
from urllib.parse import urlsplit, urlunsplit

_HANDLE_PREFIX = re.compile(r"^[a-z0-9]{10}-(.+)$")
_HAS_SCHEME = re.compile(r"^https?://", re.IGNORECASE)


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


def api_base_domain_from_host(hostname: str) -> str:
    host = hostname.strip().lower().split(":")[0]
    m = _HANDLE_PREFIX.match(host)
    return m.group(1) if m else host


def node_api_base_url(fleet_base: str, node_id: Optional[str] = None) -> str:
    return (fleet_base or "").strip().rstrip("/")
