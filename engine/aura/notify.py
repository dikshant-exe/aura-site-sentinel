"""Optional webhook alert (Slack- and Discord-compatible) for new critical problems."""

from __future__ import annotations

import json
import urllib.request
from collections.abc import Callable

from .log import log
from .models import Run
from .report import cell
from .security import UnsafeURLError, redact, validate_url

Post = Callable[[str, bytes], int]


def build_message(run: Run) -> str | None:
    lines: list[str] = []
    for target in run.targets:
        if target.state != "scanned" or target.kind == "demo":
            continue
        for finding in target.findings:
            if finding.severity == "critical" and finding.verified and finding.status in ("new", "recurring"):
                lines.append(f"- [{cell(target.name)}] {cell(finding.title)}")
        if target.resolved:
            lines.append(f"- [{cell(target.name)}] {len(target.resolved)} finding(s) resolved")
    if not any("resolved" not in line for line in lines):
        return None  # only alert when something critical is new; good news alone is not an alert
    text = "AURA: new critical problems\n" + "\n".join(lines[:12])
    return text + (f"\n{run.run_url}" if run.run_url else "")


def http_post(url: str, body: bytes) -> int:
    headers = {"Content-Type": "application/json"}
    request = urllib.request.Request(url, data=body, method="POST", headers=headers)
    with urllib.request.urlopen(request, timeout=15) as response:  # noqa: S310
        return int(response.status)


def notify(run: Run, url: str, post: Post = http_post) -> bool:
    text = build_message(run)
    if not text:
        log("notify.skipped", reason="nothing critical and new")
        return False
    try:
        validate_url(url)
        status = post(url, json.dumps({"text": text, "content": text}).encode())
    except (UnsafeURLError, OSError) as exc:
        log("notify.failed", "error", reason=redact(f"{type(exc).__name__}: {exc}")[:200])
        return False
    log("notify.sent", status=status)
    return True
