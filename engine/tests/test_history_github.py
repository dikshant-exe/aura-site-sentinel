from pathlib import Path
from typing import Any

from conftest import target_with

from aura.checks.lighthouse import parse_report, performance_findings
from aura.config import Thresholds
from aura.github import issue_body, marker, sync_issues
from aura.history import History
from aura.models import Finding, Run
from aura.report import markdown

SCOPE = {"health:/"}


def step(history: History, run_id: str, *findings: Finding, completed: set[str] = SCOPE):  # type: ignore[no-untyped-def]
    target = target_with(*findings)
    history.reconcile(target, completed, run_id, f"2026-01-0{run_id}T00:00:00Z")
    history.carried_over(target, completed)
    history.remember(target)
    history.save(Run(run_id=run_id, started_at="x", finished_at="x", targets=[target]), limit=3)
    return target


def test_lifecycle_new_persistent_resolved_recurring(tmp_path: Path, finding: Finding) -> None:
    assert step(History(tmp_path), "1", finding).findings[0].status == "new"
    second = step(History(tmp_path), "2", finding).findings[0]
    assert (second.status, second.occurrences) == ("persistent", 2)
    assert step(History(tmp_path), "3").resolved[0].status == "resolved"
    assert step(History(tmp_path), "4", finding).findings[0].status == "recurring"
    history = History(tmp_path)
    assert [e.type for e in history.events.events] == ["recurred", "resolved", "new"]
    assert len(history.index.runs) == 3
    assert sorted(p.stem for p in (tmp_path / "runs").glob("*.json")) == ["2", "3", "4"]


def test_failed_check_never_resolves_findings(tmp_path: Path, finding: Finding) -> None:
    step(History(tmp_path), "1", finding)
    target = step(History(tmp_path), "2", completed=set())
    assert not target.resolved and target.findings[0].id == finding.id


def test_corrupt_history_is_preserved(tmp_path: Path) -> None:
    (tmp_path / "state.json").write_text("{broken", encoding="utf-8")
    assert History(tmp_path).state.targets == {}
    assert (tmp_path / "state.corrupt.json").read_text(encoding="utf-8") == "{broken"


def lighthouse(score: float):  # type: ignore[no-untyped-def]
    return parse_report("/", {
        "categories": {"performance": {"score": score}, "seo": {"score": None}},
        "audits": {"largest-contentful-paint": {"numericValue": 1200}},
        "lighthouseVersion": "13",
    })


def test_scores_are_copied_and_missing_stays_missing() -> None:
    result = lighthouse(0.91)
    assert result.scores["performance"] == 91
    assert result.scores["seo"] is None and result.scores["accessibility"] is None


def test_regression_needs_history_and_a_real_drop() -> None:
    limits = Thresholds()
    assert not performance_findings("s", "u", lighthouse(0.5), [95], limits)
    assert not performance_findings("s", "u", lighthouse(0.9), [95, 94, 96], limits)
    found = performance_findings("s", "u", lighthouse(0.7), [95, 94, 96], limits)
    assert [f.rule for f in found] == ["performance-regression"]


class FakeApi:
    def __init__(self) -> None:
        self.issues: list[dict[str, Any]] = []
        self.comments = 0

    def __call__(self, method: str, path: str, body: dict[str, Any] | None) -> Any:
        if method == "GET":
            return self.issues
        if path == "/issues":
            assert body is not None
            issue = {"number": len(self.issues) + 1, "state": "open", "body": body["body"]}
            self.issues.append(issue)
            return issue
        self.comments += 1
        return {}


def test_issues_are_not_duplicated(tmp_path: Path, finding: Finding) -> None:
    history, api = History(tmp_path), FakeApi()
    run = Run(run_id="1", started_at="x", targets=[target_with(finding)])
    assert sync_issues(run, history, api, {"site"}) == [1]
    assert sync_issues(run, history, api, {"site"}) == []
    assert marker(finding.id) in api.issues[0]["body"]


def test_no_issues_for_demo_unverified_or_noncritical(tmp_path: Path, finding: Finding) -> None:
    api = FakeApi()
    cases = [
        target_with(finding, kind="demo"),
        target_with(finding.model_copy(update={"verified": False})),
        target_with(finding.model_copy(update={"severity": "serious"})),
    ]
    for target in cases:
        sync_issues(Run(run_id="1", started_at="x", targets=[target]), History(tmp_path), api, {"site"})
    assert not api.issues


def test_page_text_cannot_mention_users_or_inject_html(finding: Finding) -> None:
    finding.evidence[0].detail = "@octocat <img src=x> | pipe"
    body = issue_body(finding, Run(run_id="1", started_at="x"))
    assert "@octocat" not in body and "<img" not in body
    assert "AI diagnosis unavailable" in body
    assert "AI diagnosis" in markdown(Run(run_id="1", started_at="x", targets=[target_with(finding)]))


def test_migrate_and_too_new() -> None:
    import pytest

    from aura.history import SchemaTooNewError, migrate

    assert migrate({"schema_version": 1}, 1) == {"schema_version": 1}
    with pytest.raises(SchemaTooNewError):
        migrate({"schema_version": 9}, 1)
    out = migrate({"schema_version": 1, "a": 1}, 2, {1: lambda d: {**d, "b": 2}})
    assert out == {"schema_version": 2, "a": 1, "b": 2}
