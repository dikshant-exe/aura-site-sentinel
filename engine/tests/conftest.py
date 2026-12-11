from pathlib import Path

import pytest

from aura.models import Finding, TargetRun
from aura.util import make_finding

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def finding() -> Finding:
    return make_finding("site", "health", "page-unavailable", "Page / failed to load", "critical", "/",
                        "https://example.com/", [("navigation", "HTTP 500")], "Fix it.", verified=True)


def target_with(*findings: Finding, kind: str = "live") -> TargetRun:
    return TargetRun(id="site", name="Site", kind=kind, base_url="https://example.com/",  # type: ignore[arg-type]
                     findings=[f.model_copy(deep=True) for f in findings])
