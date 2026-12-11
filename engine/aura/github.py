"""Open GitHub issues for verified critical findings, once per fingerprint."""

from __future__ import annotations

import json
import re
import urllib.request
from collections.abc import Callable
from typing import Any

from .history import History
from .log import log
from .models import Finding, Run
from .report import cell
from .util import now

LABEL = "aura"
MAX_PER_RUN = 5
Api = Callable[[str, str, dict[str, Any] | None], Any]


def marker(finding_id: str) -> str:
    return f"<!-- aura-fingerprint:{finding_id} -->"


def github_api(repo: str, token: str) -> Api:
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise ValueError("repository must look like owner/name")

    def call(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        request = urllib.request.Request(
            f"https://api.github.com/repos/{repo}{path}",
            data=json.dumps(body).encode() if body is not None else None,
            method=method,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "aura-site-sentinel",
            },
        )
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
            return json.loads(response.read() or b"null")

    return call


def eligible(finding: Finding) -> bool:
    return finding.severity == "critical" and finding.verified and finding.status != "resolved"


def issue_body(finding: Finding, run: Run) -> str:
    lines = [
        marker(finding.id),
        f"**Severity:** {finding.severity} · **Category:** {finding.category} · **Rule:** `{finding.rule}`",
        f"**Page:** {cell(finding.url)}",
        "", "## Evidence (measured)",
        *[f"- `{e.id}` {e.kind}: {cell(e.detail)}" for e in finding.evidence],
        "", "## Suggested repair (rule-based)", cell(finding.remediation),
    ]
    d = finding.diagnosis
    if d and d.status == "ok":
        lines += [
            "", f"## AI interpretation ({cell(d.model)}, confidence {d.confidence:.0%})",
            "_Generated from the evidence above. Review before acting._", "",
            cell(d.summary), "", f"**Likely cause:** {cell(d.likely_cause)}", "",
            "**Repairs:**", *[f"- {cell(r)}" for r in d.repairs],
            "", "**Verify:**", *[f"- {cell(v)}" for v in d.verification],
        ]
    else:
        lines += ["", "_AI diagnosis unavailable for this finding._"]
    if run.run_url:
        lines += ["", f"[Workflow run]({run.run_url})"]
    return "\n".join(lines)


def existing_issues(api: Api) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for page in range(1, 11):
        items = api("GET", f"/issues?state=all&labels={LABEL}&per_page=100&page={page}", None)
        for item in items:
            match = re.search(r"aura-fingerprint:([0-9a-f]{16})", item.get("body") or "")
            # Prefer an open issue when a fingerprint has several.
            if match and (match[1] not in found or item["state"] == "open"):
                found[match[1]] = item
        if len(items) < 100:
            break
    return found


def sync_issues(run: Run, history: History, api: Api, allowed_targets: set[str]) -> list[int]:
    existing = existing_issues(api)
    created: list[int] = []
    for target in run.targets:
        if target.id not in allowed_targets or target.kind == "demo":
            continue
        records = history.state.targets.get(target.id, {})
        for finding in target.findings:
            if not eligible(finding):
                continue
            issue = existing.get(finding.id)
            if issue and issue["state"] == "closed" and finding.status == "recurring":
                api("PATCH", f"/issues/{issue['number']}", {"state": "open"})
                api("POST", f"/issues/{issue['number']}/comments",
                    {"body": f"AURA detected this problem again in run `{run.run_id}`."})
            if issue is None:
                if len(created) >= MAX_PER_RUN:
                    log("issues.limit", "error", limit=MAX_PER_RUN)
                    continue
                issue = api("POST", "/issues", {
                    "title": f"[AURA] {finding.title.replace('@', '')}",
                    "body": issue_body(finding, run), "labels": [LABEL],
                })
                existing[finding.id] = issue
                created.append(issue["number"])
                history._event(now(), run.run_id, target.id, "issue-opened",
                               f"Issue #{issue['number']}: {finding.title}", finding.severity, finding.id)
            finding.issue_number = issue["number"]
            if finding.id in records:
                records[finding.id].finding.issue_number = issue["number"]
        for finding in target.resolved:
            issue = existing.get(finding.id)
            if issue and issue["state"] == "open":
                api("POST", f"/issues/{issue['number']}/comments", {
                    "body": f"AURA no longer detects this problem (run `{run.run_id}`). "
                            "Please verify and close."
                })
    return created
