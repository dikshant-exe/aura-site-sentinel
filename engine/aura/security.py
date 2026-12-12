"""Redaction and URL safety. Everything that leaves the engine passes through here."""

from __future__ import annotations

import ipaddress
import os
import re
import socket
from urllib.parse import urlsplit, urlunsplit

SECRET_ENV = ("ZAI_API_KEY", "GITHUB_TOKEN", "GH_TOKEN", "AURA_WEBHOOK_URL")
_PATTERNS = [
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{8,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\b[a-f0-9]{32}\.[A-Za-z0-9]{12,}\b"),  # Z.ai key shape
    re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}"),
    re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"),
]
_QUERY = re.compile(r"(https?://[^\s\"'<>?#]+)[?#][^\s\"'<>)]*")


def redact(text: str) -> str:
    """Remove known secret values, token-shaped strings, and URL query strings."""
    for name in SECRET_ENV:
        value = os.environ.get(name, "")
        if len(value) >= 6:
            text = text.replace(value, "[REDACTED]")
    for pattern in _PATTERNS:
        text = pattern.sub("[REDACTED]", text)
    return _QUERY.sub(r"\1?[query removed]", text)


def strip_query(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


class UnsafeURLError(ValueError):
    pass


def validate_url(url: str, *, resolve: bool = True) -> str:
    """Reject anything that is not a public http(s) URL."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise UnsafeURLError(f"only http(s) URLs are allowed: {url!r}")
    if not parts.hostname:
        raise UnsafeURLError(f"URL has no host: {url!r}")
    if parts.username or parts.password:
        raise UnsafeURLError("credentials in URLs are not allowed")
    host = parts.hostname
    if host == "localhost" or host.endswith((".local", ".internal", ".localhost")):
        raise UnsafeURLError(f"private host not allowed: {host}")
    addresses: list[str] = []
    try:
        addresses = [str(ipaddress.ip_address(host))]
    except ValueError:
        if resolve:
            try:
                addresses = [str(info[4][0]) for info in socket.getaddrinfo(host, None)]
            except socket.gaierror:
                return url  # unresolvable: the availability check reports it
    for address in addresses:
        if not ipaddress.ip_address(address.split("%")[0]).is_global:
            raise UnsafeURLError(f"host resolves to a non-public address: {host}")
    return url
