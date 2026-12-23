from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

_BLOCKED_HOSTS = {"localhost", "metadata.google.internal"}


def assert_public_http_url(url: str) -> str:
    """Reject non-http(s) URLs and hosts that resolve to private or link-local addresses."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Only public http(s) URLs can be fetched.")
    host = parsed.hostname.lower().rstrip(".")
    if host in _BLOCKED_HOSTS or host.endswith(".local") or host.endswith(".internal"):
        raise ValueError("That host is not allowed.")
    try:
        addresses = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
    except socket.gaierror as exc:
        raise ValueError("The host could not be resolved.") from exc
    seen = False
    for *_, sockaddr in addresses:
        ip = ipaddress.ip_address(sockaddr[0])
        seen = True
        if not ip.is_global or ip.is_multicast:
            raise ValueError("Refusing to fetch a non-public address.")
    if not seen:
        raise ValueError("The host could not be resolved.")
    return parsed.geturl()
