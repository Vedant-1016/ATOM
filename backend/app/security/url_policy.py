from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

from app.core.exceptions import ForbiddenError, ValidationError

_ALLOWED_SCHEMES = {"http", "https"}
_BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata",
}


def _is_ip_blocked(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_external_url(url: str, *, resolve_dns: bool = False) -> str:
    """Block non-HTTP(S) schemes, private/loopback/metadata IPs, and SSRF attempts."""
    raw = (url or "").strip()
    if not raw:
        raise ValidationError("URL cannot be empty.")

    parsed = urlparse(raw)
    if parsed.scheme.lower() not in _ALLOWED_SCHEMES:
        raise ForbiddenError(
            f"Disallowed URL scheme '{parsed.scheme}'. Only http and https are permitted.",
            details={"url": raw[:200]},
        )

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise ValidationError("URL is missing a valid hostname.", details={"url": raw[:200]})

    if hostname in _BLOCKED_HOSTNAMES or hostname.endswith(".local"):
        raise ForbiddenError(
            f"Blocked internal hostname '{hostname}' (SSRF policy).",
            details={"hostname": hostname},
        )

    # Check literal IP addresses directly.
    try:
        ip = ipaddress.ip_address(hostname)
        if _is_ip_blocked(ip):
            raise ForbiddenError(
                f"Blocked non-public IP address '{hostname}' (SSRF policy).",
                details={"hostname": hostname},
            )
    except ValueError:
        # Hostname is a domain name, not a literal IP.
        if resolve_dns:
            try:
                infos = socket.getaddrinfo(hostname, parsed.port or 443, type=socket.SOCK_STREAM)
                for info in infos:
                    resolved_ip = ipaddress.ip_address(info[4][0])
                    if _is_ip_blocked(resolved_ip):
                        raise ForbiddenError(
                            f"Domain '{hostname}' resolved to blocked IP '{resolved_ip}'.",
                            details={"hostname": hostname, "ip": str(resolved_ip)},
                        )
            except socket.gaierror:
                # Let caller's HTTP layer treat unresolvable hosts as unreachable.
                pass

    return raw


def extract_canonical_domain(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower().strip(".")
    if not host:
        return None
    if host.startswith("www."):
        host = host[4:]
    return host or None
