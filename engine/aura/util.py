"""Small shared helpers."""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

from .models import Category, Evidence, Finding, Severity
from .security import redact

WHY_BY_CATEGORY = {
    "health": "Visitors may see a broken or incomplete page.",
    "accessibility": "People using a keyboard or assistive technology may be unable to use this part of the page.",
    "performance": "Slow or unstable pages lose visitors and rank lower in search.",
    "security": "Weak protections make attacks on the site or its visitors easier.",
    "seo": "Search engines and link previews may present this page poorly.",
    "trust": "Visitors may not be able to tell how the site handles their information.",
}
WHY = {
    "page-unavailable": "Visitors cannot use this page at all.",
    "broken-link": "Visitors who follow the link reach an error page.",
    "tls-invalid": "Browsers warn visitors away from the site.",
    "tls-expiring": "When the certificate expires browsers will warn visitors away.",
    "private-address-contact": "The scanned site made the scanner connect to an internal network address, "
    "which can be used to probe private systems.",
}


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def digest(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:16]


def stable(text: str) -> str:
    """Strip volatile fragments (ports, long numbers, hashes) so fingerprints survive across runs."""
    text = re.sub(r"(127\.0\.0\.1|localhost):\d+", r"\1", text)
    text = re.sub(r"\b[0-9a-f]{8,}\b", "#", text)
    return re.sub(r"\d{4,}", "#", text)


def make_finding(
    target: str,
    category: Category,
    rule: str,
    title: str,
    severity: Severity,
    page: str,
    url: str,
    evidence: Iterable[tuple[str, str]],
    remediation: str,
    *,
    key: str = "",
    selector: str = "",
    help_url: str = "",
    verified: bool = False,
    why: str = "",
    manual: bool = False,
) -> Finding:
    items = [
        Evidence(id=f"E{i}", kind=kind, detail=redact(detail)[:600])
        for i, (kind, detail) in enumerate(evidence, 1)
    ]
    return Finding(
        id=digest(target, category, rule, page, stable(key or selector)),
        category=category,
        rule=rule,
        title=redact(title)[:200],
        severity=severity,
        page=page,
        url=redact(url),
        selector=redact(selector)[:300],
        evidence=items,
        remediation=remediation,
        help_url=help_url,
        verified=verified,
        why=why or WHY.get(rule) or WHY_BY_CATEGORY[category],
        manual=manual,
    )


def atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(content)
    os.replace(tmp, path)
