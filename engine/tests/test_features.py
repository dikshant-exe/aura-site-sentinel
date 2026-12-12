import json
from datetime import date
from pathlib import Path

from conftest import target_with

from aura.checks.seo import seo_findings, site_findings
from aura.config import IgnoreRule
from aura.history import History
from aura.models import Run
from aura.notify import build_message, notify
from aura.suppress import apply_ignores
from aura.util import make_finding

GOOD = {"title": "A good page title", "description": "d", "robots": "", "h1": 1, "canonical": True, "og": []}


def test_seo_clean_and_broken_pages() -> None:
    assert not seo_findings("s", "/", "u", GOOD)
    bad = {"title": "", "description": "", "robots": "noindex", "h1": 2, "canonical": False,
           "og": ["og:image"]}
    assert {f.rule for f in seo_findings("s", "/", "u", bad)} == {
        "missing-title", "missing-meta-description", "multiple-h1", "noindex", "missing-canonical",
        "missing-open-graph",
    }


def test_site_files_unknown_is_not_reported() -> None:
    statuses = {"https://a.test/robots.txt": 404, "https://a.test/sitemap.xml": 0}
    found = site_findings("s", "https://a.test/", lambda u: u, lambda u: statuses[u])
    assert [f.rule for f in found] == ["missing-robots-txt"]


def test_ignore_rules_respect_page_and_expiry() -> None:
    f = make_finding("s", "security", "missing-csp", "t", "minor", "/", "u", [("h", "x")], "r")
    rule = IgnoreRule(rule="missing-csp", page="/", reason="host limit")
    assert apply_ignores([f], [rule], date(2026, 1, 1)) == ([], 1)
    assert apply_ignores([f], [rule.model_copy(update={"page": "/other"})], date(2026, 1, 1))[1] == 0
    expired = rule.model_copy(update={"until": date(2026, 1, 1)})
    assert apply_ignores([f], [expired], date(2026, 1, 2))[1] == 0


def test_webhook_only_for_new_critical_live_findings(finding) -> None:  # type: ignore[no-untyped-def]
    sent: list[bytes] = []

    def post(url: str, body: bytes) -> int:
        sent.append(body)
        return 204

    run = Run(run_id="1", started_at="x", targets=[target_with(finding)])
    assert notify(run, "https://hooks.example.com/x", post)
    assert "failed to load" in json.loads(sent[0])["text"]
    persistent = finding.model_copy(update={"status": "persistent"})
    assert build_message(Run(run_id="1", started_at="x", targets=[target_with(persistent)])) is None
    assert build_message(Run(run_id="1", started_at="x", targets=[target_with(finding, kind="demo")])) is None
    assert not notify(run, "http://127.0.0.1/x", post) and len(sent) == 1


def test_badge_is_written(tmp_path: Path, finding) -> None:  # type: ignore[no-untyped-def]
    target = target_with(finding)
    target.state = "scanned"
    History(tmp_path).save(Run(run_id="1", started_at="x", finished_at="x", targets=[target]), limit=3)
    badge = json.loads((tmp_path / "badge.json").read_text())
    assert badge["color"] == "red" and badge["message"] == "1 open, 1 critical"
