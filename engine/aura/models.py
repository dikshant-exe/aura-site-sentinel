"""Validated data model. Deterministic measurements and AI interpretation are separate types."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = 1

Severity = Literal["critical", "serious", "moderate", "minor"]
Category = Literal["health", "accessibility", "performance", "security", "seo", "trust"]
Status = Literal["new", "persistent", "recurring", "resolved"]

SEVERITY_ORDER: dict[str, int] = {"critical": 0, "serious": 1, "moderate": 2, "minor": 3}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Evidence(Strict):
    id: str
    kind: str
    detail: str


class Diagnosis(Strict):
    """AI-generated interpretation. Never a measurement."""

    status: Literal["ok", "unavailable"]
    reason: str = ""
    model: str = ""
    generated_at: str = ""
    summary: str = ""
    likely_cause: str = ""
    affected_functionality: str = ""
    user_impact: str = ""
    severity: Severity | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    repairs: list[str] = Field(default_factory=list)
    verification: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)


class Finding(Strict):
    id: str
    category: Category
    rule: str
    title: str
    severity: Severity
    page: str
    url: str
    selector: str = ""
    evidence: list[Evidence]
    remediation: str
    help_url: str = ""
    verified: bool = False
    status: Status = "new"
    first_seen: str = ""
    last_seen: str = ""
    resolved_at: str = ""
    occurrences: int = 1
    issue_number: int | None = None
    why: str = ""
    manual: bool = False  # an observation a human must confirm
    resolution: str = ""
    diagnosis: Diagnosis | None = None


class PageResult(Strict):
    path: str
    url: str
    http_status: int | None = None
    load_ms: int | None = None
    title: str = ""
    ok: bool = False
    error: str = ""
    links_checked: int = 0


class LighthouseResult(Strict):
    page: str
    form_factor: Literal["mobile"] = "mobile"
    scores: dict[str, int | None] = Field(default_factory=dict)
    metrics: dict[str, float | None] = Field(default_factory=dict)
    version: str = ""
    error: str = ""
    runs: int = 1


class VisualResult(Strict):
    page: str
    viewport: Literal["desktop", "mobile"]
    status: Literal["baseline", "unchanged", "changed", "unstable", "error"]
    diff_ratio: float | None = None
    current: str = ""
    previous: str = ""
    diff: str = ""
    note: str = ""


class TLSResult(Strict):
    applicable: bool
    host: str = ""
    valid: bool | None = None
    issuer: str = ""
    expires_at: str = ""
    days_remaining: int | None = None
    error: str = ""


class ThirdParty(Strict):
    host: str
    tracker: bool
    pages: list[str]


class TargetRun(Strict):
    id: str
    name: str
    kind: Literal["demo", "live"]
    base_url: str
    state: Literal["scanned", "skipped"] = "scanned"
    note: str = ""
    available: bool = False
    pages: list[PageResult] = Field(default_factory=list)
    lighthouse: list[LighthouseResult] = Field(default_factory=list)
    visual: list[VisualResult] = Field(default_factory=list)
    tls: TLSResult = Field(default_factory=lambda: TLSResult(applicable=False))
    findings: list[Finding] = Field(default_factory=list)
    resolved: list[Finding] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    suppressed: int = 0
    third_parties: list[ThirdParty] = Field(default_factory=list)


class AISummary(Strict):
    status: Literal["ok", "partial", "unavailable", "disabled"] = "disabled"
    model: str = ""
    calls: int = 0
    diagnosed: int = 0
    cached: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    reason: str = ""


class Run(Strict):
    schema_version: int = SCHEMA_VERSION
    run_id: str
    started_at: str
    finished_at: str = ""
    trigger: str = "local"
    commit: str = ""
    run_url: str = ""
    targets: list[TargetRun] = Field(default_factory=list)
    ai: AISummary = Field(default_factory=AISummary)


class TargetSummary(Strict):
    id: str
    name: str
    kind: Literal["demo", "live"]
    state: Literal["scanned", "skipped"]
    available: bool
    counts: dict[str, int]
    by_category: dict[str, int]
    new: int
    resolved: int
    scores: dict[str, int | None]
    metrics: dict[str, float | None]
    page_scores: dict[str, int] = Field(default_factory=dict)


class IndexEntry(Strict):
    run_id: str
    finished_at: str
    trigger: str
    commit: str
    run_url: str
    ai_status: str
    targets: list[TargetSummary]


class Index(Strict):
    schema_version: int = SCHEMA_VERSION
    runs: list[IndexEntry] = Field(default_factory=list)


class Event(Strict):
    at: str
    run_id: str
    target: str
    type: Literal["new", "resolved", "recurred", "visual-change", "issue-opened", "dependency-change"]
    title: str
    severity: Severity | None = None
    finding_id: str = ""


class Events(Strict):
    schema_version: int = SCHEMA_VERSION
    events: list[Event] = Field(default_factory=list)


class Record(Strict):
    """Long-term memory for one finding."""

    finding: Finding
    open: bool = True
    evidence_hash: str = ""


class State(Strict):
    schema_version: int = SCHEMA_VERSION
    targets: dict[str, dict[str, Record]] = Field(default_factory=dict)
    dependencies: dict[str, list[str]] = Field(default_factory=dict)
