"""Real Chromium + axe + Lighthouse against the fixtures. Requires `npm ci` and Playwright Chromium."""

import shutil
from pathlib import Path

import pytest
from conftest import ROOT

from aura.config import load_config
from aura.models import Run
from aura.pipeline import run_pipeline

pytestmark = pytest.mark.browser

EXPECTED = {
    "broken-link", "js-exception", "console-error", "failed-resource", "broken-image",
    "missing-viewport", "horizontal-overflow", "image-alt", "label", "color-contrast",
    "heading-order", "aria-roles", "keyboard-unreachable", "focus-not-visible", "tabindex",
    "weak-alt-text", "vague-link-text", "missing-privacy-policy",
}


def test_pipeline_detects_remembers_and_resolves(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ZAI_API_KEY", raising=False)
    site = tmp_path / "site"
    shutil.copytree(ROOT / "fixtures" / "site", site)
    shutil.copytree(ROOT / "node_modules" / "axe-core", tmp_path / "node_modules" / "axe-core")
    config = load_config(ROOT / "config" / "aura.json")
    config.targets = [config.targets[0]]
    config.targets[0].fixture_dir = "site"
    config.targets[0].lighthouse_pages = 0
    data = tmp_path / "data"

    first = run_pipeline(tmp_path, data, config).targets[0]
    assert {f.rule for f in first.findings} >= EXPECTED
    assert not [
        f for f in first.findings
        if f.page == "/" and f.category not in ("security", "seo", "trust") and f.rule != "broken-link"
    ]
    assert {"missing-csp", "missing-meta-description"} <= {f.rule for f in first.findings}
    assert all(f.status == "new" and f.evidence for f in first.findings)
    assert [p.path for p in first.pages].count("/") == 1 and len(first.pages) == 4
    assert {v.status for v in first.visual} == {"baseline"}

    (site / "mobile.html").write_text(
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Fixed layout page</title>'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<link rel="icon" href="icon.svg">'
        '</head><body style="background:#123;color:#fff"><main><h1>Fixed</h1></main></body></html>',
        encoding="utf-8",
    )
    second = run_pipeline(tmp_path, data, config).targets[0]
    assert {"missing-viewport", "horizontal-overflow"} <= {f.rule for f in second.resolved}
    assert all(f.status == "persistent" for f in second.findings)
    changed = {v.page for v in second.visual if v.status == "changed"}
    assert changed == {"/mobile.html"}
    stored = Run.model_validate_json((data / "latest.json").read_text(encoding="utf-8"))
    assert stored.ai.status == "unavailable"
    assert "127.0.0.1" not in (data / "latest.json").read_text(encoding="utf-8")


def test_lighthouse_measures_a_real_page() -> None:
    from playwright.sync_api import sync_playwright

    from aura.checks.lighthouse import run_lighthouse
    from aura.server import serve

    with sync_playwright() as p:
        chrome = p.chromium.executable_path
    with serve(ROOT / "fixtures" / "site") as url:
        result = run_lighthouse(ROOT, chrome, url, "/")
    assert not result.error
    assert isinstance(result.scores["performance"], int)
