"""Markdown report for the Actions job summary and the data branch."""

from __future__ import annotations

from .models import SEVERITY_ORDER, Run


def cell(text: str) -> str:
    """Page-derived text must not break tables, inject HTML, or mention GitHub users."""
    flat = " ".join(text.split())
    return flat.replace("|", "\\|").replace("<", "&lt;").replace("@", "@​")


def markdown(run: Run) -> str:
    lines = [
        f"# AURA report {run.run_id}", "",
        f"Trigger: `{run.trigger}` · Finished: {run.finished_at} · AI diagnosis: **{run.ai.status}**"
        + (f" ({cell(run.ai.reason)})" if run.ai.reason else ""), "",
    ]
    for target in run.targets:
        lines += [f"## {cell(target.name)}" + (" (demonstration)" if target.kind == "demo" else ""), ""]
        if target.state == "skipped":
            lines += [f"Skipped: {cell(target.note)}", ""]
            continue
        new = sum(f.status == "new" for f in target.findings)
        lines += [
            f"{len(target.pages)} page(s) tested · {len(target.findings)} open finding(s) · "
            f"{new} new · {len(target.resolved)} resolved", "",
        ]
        for result in target.lighthouse:
            detail = result.error or ", ".join(f"{k} {v}" for k, v in result.scores.items())
            lines.append(f"- Lighthouse `{result.page}`: {cell(detail)}")
        if target.findings:
            lines += ["", "| Severity | Status | Page | Finding |", "|---|---|---|---|"]
            for f in sorted(target.findings, key=lambda f: SEVERITY_ORDER[f.severity]):
                lines.append(f"| {f.severity} | {f.status} | {cell(f.page)} | {cell(f.title)} |")
        if target.errors:
            lines += ["", "Checks that could not run:"] + [f"- {cell(e)}" for e in target.errors]
        lines.append("")
    return "\n".join(lines)
