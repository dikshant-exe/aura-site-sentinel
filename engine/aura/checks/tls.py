"""TLS certificate validity and expiry."""

from __future__ import annotations

import socket
import ssl
from datetime import UTC, datetime
from urllib.parse import urlsplit

from ..models import Finding, TLSResult
from ..util import make_finding


def inspect_tls(url: str, timeout: float = 10.0) -> TLSResult:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        return TLSResult(applicable=False, host=parts.hostname or "")
    host = parts.hostname
    try:
        context = ssl.create_default_context()
        with (
            socket.create_connection((host, parts.port or 443), timeout=timeout) as raw,
            context.wrap_socket(raw, server_hostname=host) as tls,
        ):
            cert = tls.getpeercert()
        if not cert:
            return TLSResult(applicable=True, host=host, error="no certificate returned")
        expires = datetime.fromtimestamp(ssl.cert_time_to_seconds(str(cert["notAfter"])), UTC)
        issuer: dict[str, str] = {}
        for rdn in cert.get("issuer", ()):
            for pair in rdn:
                issuer[str(pair[0])] = str(pair[1])
        return TLSResult(
            applicable=True,
            host=host,
            valid=True,
            issuer=str(issuer.get("organizationName", "")),
            expires_at=expires.isoformat(timespec="seconds"),
            days_remaining=(expires - datetime.now(UTC)).days,
        )
    except ssl.SSLCertVerificationError as exc:
        return TLSResult(applicable=True, host=host, valid=False, error=exc.verify_message)
    except (OSError, ssl.SSLError) as exc:
        # Could not connect: unknown, not "invalid".
        return TLSResult(applicable=True, host=host, valid=None, error=type(exc).__name__)


def tls_findings(target: str, url: str, result: TLSResult, warn_days: int) -> list[Finding]:
    if not result.applicable:
        return []
    if result.valid is False:
        return [
            make_finding(
                target, "security", "tls-invalid", f"TLS certificate for {result.host} is not valid",
                "critical", "TLS", url, [("tls", f"Verification failed: {result.error}")],
                "Install a certificate from a trusted authority that matches the host name.",
                verified=True,
            )
        ]
    if result.days_remaining is not None and result.days_remaining < warn_days:
        return [
            make_finding(
                target, "security", "tls-expiring", f"TLS certificate for {result.host} expires soon",
                "critical" if result.days_remaining < 3 else "serious", "TLS", url,
                [("tls", f"Expires {result.expires_at} ({result.days_remaining} days left)")],
                "Renew the certificate and enable automatic renewal.", verified=True,
            )
        ]
    return []
