"""Regression memory: classifies findings and persists validated JSON history."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from .ai import evidence_hash
from .log import log
from .models import (
    SCHEMA_VERSION,
    Diagnosis,
    Event,
    Events,
    Index,
    IndexEntry,
    Record,
    Run,
    State,
    TargetRun,
    TargetSummary,
)
from .util import atomic_write

EVENT_LIMIT = 500
RESOLVED_LIMIT = 200


class SchemaTooNewError(RuntimeError):
    """Stored data was written by a newer AURA. Refuse to touch it rather than lose information."""


Migration = Callable[[dict[str, Any]], dict[str, Any]]
MIGRATIONS: dict[int, Migration] = {}  # version N -> function that upgrades N to N + 1


def migrate(
    data: dict[str, Any], current: int = SCHEMA_VERSION, migrations: dict[int, Migration] | None = None
) -> dict[str, Any]:
    table = MIGRATIONS if migrations is None else migrations
    version = int(data.get("schema_version", 1))
    if version > current:
        raise SchemaTooNewError(f"data schema {version} is newer than supported version {current}")
    while version < current:
        data = table[version](data)
        version += 1
        data["schema_version"] = version
    return data


def _load[M: BaseModel](path: Path, model: type[M]) -> M:
    if not path.is_file():
        return model()
    try:
        return model.model_validate(migrate(json.loads(path.read_text(encoding="utf-8"))))
    except (ValueError, KeyError, TypeError):
        # Keep the damaged file for inspection instead of silently overwriting it.
        path.replace(path.with_suffix(".corrupt.json"))
        log("history.corrupt", "error", file=path.name)
        return model()


class History:
    def __init__(self, data_dir: Path) -> None:
        self.dir = data_dir
        self.state = _load(data_dir / "state.json", State)
        self.index = _load(data_dir / "index.json", Index)
        self.events = _load(data_dir / "events.json", Events)

    def diagnosis_cache(self) -> dict[str, tuple[str, Diagnosis]]:
        return {
            finding_id: (record.evidence_hash, record.finding.diagnosis)
            for records in self.state.targets.values()
            for finding_id, record in records.items()
            if record.finding.diagnosis
        }

    def performance_history(self, target: str, page: str) -> list[int]:
        return [
            summary.page_scores[page]
            for entry in self.index.runs
            for summary in entry.targets
            if summary.id == target and page in summary.page_scores
        ]

    def has_scanned(self, target: str) -> bool:
        return any(s.id == target and s.state == "scanned" for e in self.index.runs for s in e.targets)

    def reconcile(self, target: TargetRun, completed: set[str], run_id: str, at: str) -> None:
        """Mark findings new/persistent/recurring and resolve only what was actually re-tested."""
        records = self.state.targets.setdefault(target.id, {})
        current = {f.id: f for f in target.findings}
        target.findings = list(current.values())
        for finding in target.findings:
            record = records.get(finding.id)
            event = None
            if record is None:
                finding.status, finding.first_seen, finding.occurrences = "new", at, 1
                event = "new"
            else:
                old = record.finding
                finding.first_seen = old.first_seen
                finding.issue_number = old.issue_number
                finding.diagnosis = finding.diagnosis or old.diagnosis
                finding.occurrences = old.occurrences + 1
                if not record.open:
                    finding.status, event = "recurring", "recurred"
                else:
                    finding.status = "persistent"
                # A heuristic or noisy measurement becomes verified once it reproduces.
                finding.verified = finding.verified or (record.open and not finding.manual)
            finding.last_seen = at
            if event:
                self._event(at, run_id, target.id, event, finding.title, finding.severity, finding.id)
        for finding_id, record in records.items():
            old = record.finding
            if not record.open or finding_id in current or f"{old.category}:{old.page}" not in completed:
                continue
            record.open = False
            old.status, old.resolved_at = "resolved", at
            target.resolved.append(old.model_copy(deep=True))
            self._event(at, run_id, target.id, "resolved", old.title, old.severity, finding_id)

    def open_pages(self, target_id: str) -> set[str]:
        return {r.finding.page for r in self.state.targets.get(target_id, {}).values() if r.open}

    def resolve_removed(self, target: TargetRun, gone: set[str], run_id: str, at: str) -> None:
        """Close findings whose page now returns 404 or 410: the page, and so the problem, is gone."""
        for finding_id, record in self.state.targets.get(target.id, {}).items():
            old = record.finding
            if record.open and old.page in gone:
                record.open = False
                old.status, old.resolved_at, old.resolution = "resolved", at, "page-removed"
                target.resolved.append(old.model_copy(deep=True))
                title = f"{old.title} (page removed)"
                self._event(at, run_id, target.id, "resolved", title, old.severity, finding_id)

    def track_dependencies(self, target: TargetRun, run_id: str, at: str) -> None:
        hosts = {d.host for d in target.third_parties}
        trackers = {d.host for d in target.third_parties if d.tracker}
        previous = self.state.dependencies.get(target.id)
        if previous is not None:
            for host in sorted(hosts - set(previous)):
                label = " (tracker)" if host in trackers else ""
                self._event(at, run_id, target.id, "dependency-change", f"New host: {host}{label}")
            for host in sorted(set(previous) - hosts):
                self._event(at, run_id, target.id, "dependency-change", f"Host no longer used: {host}")
        self.state.dependencies[target.id] = sorted(hosts)

    def carried_over(self, target: TargetRun, completed: set[str]) -> None:
        """Keep open findings visible when their check could not run this time."""
        current = {f.id for f in target.findings}
        for finding_id, record in self.state.targets.get(target.id, {}).items():
            scope = f"{record.finding.category}:{record.finding.page}"
            if record.open and finding_id not in current and scope not in completed:
                kept = record.finding.model_copy(deep=True)
                kept.status = "persistent"
                target.findings.append(kept)

    def remember(self, target: TargetRun) -> None:
        records = self.state.targets.setdefault(target.id, {})
        for finding in target.findings:
            records[finding.id] = Record(
                finding=finding.model_copy(deep=True), open=True, evidence_hash=evidence_hash(finding)
            )
        closed = sorted(
            (k for k, r in records.items() if not r.open),
            key=lambda k: records[k].finding.resolved_at, reverse=True,
        )
        for key in closed[RESOLVED_LIMIT:]:
            del records[key]

    def _event(self, at: str, run_id: str, target: str, kind: str, title: str,
               severity: str | None = None, finding_id: str = "") -> None:
        self.events.events.insert(0, Event.model_validate(dict(
            at=at, run_id=run_id, target=target, type=kind, title=title,
            severity=severity, finding_id=finding_id,
        )))
        del self.events.events[EVENT_LIMIT:]

    @staticmethod
    def summarise(target: TargetRun) -> TargetSummary:
        counts = {s: 0 for s in ("critical", "serious", "moderate", "minor")}
        categories = {c: 0 for c in ("health", "accessibility", "performance", "security", "seo", "trust")}
        for finding in target.findings:
            counts[finding.severity] += 1
            categories[finding.category] += 1
        ok = [r for r in target.lighthouse if not r.error]


        def mean(values: list[float]) -> float | None:
            return round(sum(values) / len(values), 3) if values else None

        scores: dict[str, int | None] = {}
        for name in ("performance", "accessibility", "best-practices", "seo"):
            value = mean([float(v) for r in ok if (v := r.scores.get(name)) is not None])
            scores[name] = None if value is None else round(value)
        metrics = {
            name: mean([m for r in ok if (m := r.metrics.get(name)) is not None])
            for name in ("lcp_ms", "cls", "tbt_ms")
        }
        return TargetSummary(
            id=target.id, name=target.name, kind=target.kind, state=target.state,
            available=target.available, counts=counts, by_category=categories,
            new=sum(f.status == "new" for f in target.findings), resolved=len(target.resolved),
            scores=scores, metrics=metrics,
            page_scores={r.page: v for r in ok if (v := r.scores.get("performance")) is not None},
        )

    def save(self, run: Run, limit: int) -> None:
        for target in run.targets:
            for visual in target.visual:
                if visual.status == "changed":
                    self._event(run.finished_at, run.run_id, target.id, "visual-change",
                                f"Layout changed on {visual.page} ({visual.viewport})")
        self.index.runs = [e for e in self.index.runs if e.run_id != run.run_id]
        self.index.runs.append(IndexEntry(
            run_id=run.run_id, finished_at=run.finished_at, trigger=run.trigger, commit=run.commit,
            run_url=run.run_url, ai_status=run.ai.status,
            targets=[self.summarise(t) for t in run.targets],
        ))
        self.index.runs = self.index.runs[-limit:]
        run_json = run.model_dump_json(indent=1)
        atomic_write(self.dir / "runs" / f"{run.run_id}.json", run_json)
        atomic_write(self.dir / "latest.json", run_json)
        live = next((t for t in run.targets if t.kind == "live" and t.state == "scanned"), None)
        if live:
            critical = sum(f.severity == "critical" for f in live.findings)
            color = "red" if critical else "yellow" if live.findings else "brightgreen"
            badge = {"schemaVersion": 1, "label": "AURA", "color": color,
                     "message": f"{len(live.findings)} open, {critical} critical"}
            atomic_write(self.dir / "badge.json", json.dumps(badge))
        self.flush()
        keep = {e.run_id for e in self.index.runs}
        for path in (self.dir / "runs").glob("*.json"):
            if path.stem not in keep:
                path.unlink()

    def flush(self) -> None:
        atomic_write(self.dir / "state.json", self.state.model_dump_json(indent=1))
        atomic_write(self.dir / "index.json", self.index.model_dump_json(indent=1))
        atomic_write(self.dir / "events.json", self.events.model_dump_json(indent=1))
