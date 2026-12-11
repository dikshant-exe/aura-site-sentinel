"""Structured JSON logging with secret redaction."""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime

from .security import redact


def log(event: str, level: str = "info", **fields: object) -> None:
    record = {"ts": datetime.now(UTC).isoformat(timespec="seconds"), "level": level, "event": event, **fields}
    print(redact(json.dumps(record, default=str)), file=sys.stderr, flush=True)
    if level == "error" and os.environ.get("GITHUB_ACTIONS"):
        print(f"::warning::{redact(event)}", flush=True)
