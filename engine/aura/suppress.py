"""Accepted findings: known, documented limits that should not clutter results."""

from __future__ import annotations

from datetime import date

from .config import IgnoreRule
from .models import Finding


def apply_ignores(findings: list[Finding], rules: list[IgnoreRule], today: date) -> tuple[list[Finding], int]:
    """Drop findings matched by an unexpired rule. Expired rules stop matching, so the finding returns."""
    active = [r for r in rules if r.until is None or r.until >= today]
    kept = [
        f for f in findings
        if not any(r.rule == f.rule and r.page in ("*", f.page) for r in active)
    ]
    return kept, len(findings) - len(kept)
