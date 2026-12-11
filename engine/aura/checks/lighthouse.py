"""Lighthouse measurements. Scores are copied from the tool's JSON report, never derived by hand."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from ..config import Thresholds
from ..models import Finding, LighthouseResult, Severity
from ..security import redact
from ..util import make_finding

CATEGORIES = ("performance", "accessibility", "best-practices", "seo")
METRICS = {
    "lcp_ms": "largest-contentful-paint",
    "cls": "cumulative-layout-shift",
    "tbt_ms": "total-blocking-time",
    "fcp_ms": "first-contentful-paint",
    "si_ms": "speed-index",
}


def parse_report(page: str, report: dict[str, Any]) -> LighthouseResult:
    error = (report.get("runtimeError") or {}).get("message", "")
    scores: dict[str, int | None] = {}
    for name in CATEGORIES:
        score = (report.get("categories", {}).get(name) or {}).get("score")
        scores[name] = None if score is None else round(score * 100)
    metrics: dict[str, float | None] = {}
    for key, audit in METRICS.items():
        value = (report.get("audits", {}).get(audit) or {}).get("numericValue")
        metrics[key] = None if value is None else round(float(value), 3)
    return LighthouseResult(page=page, scores=scores, metrics=metrics, error=error,
                            version=report.get("lighthouseVersion", ""))


def run_lighthouse(root: Path, chrome: str, url: str, page: str, timeout: int = 180) -> LighthouseResult:
    binary = root / "node_modules" / ".bin" / "lighthouse"
    if not binary.exists():
        return LighthouseResult(page=page, error="lighthouse is not installed; run `npm ci`")
    # Lighthouse runs a third-party page in Chrome: give it no secrets.
    env = {k: v for k, v in os.environ.items() if k not in ("ZAI_API_KEY", "GITHUB_TOKEN", "GH_TOKEN")}
    env["CHROME_PATH"] = chrome
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "report.json"
        command = [
            str(binary), url, "--output=json", f"--output-path={out}", "--quiet",
            "--chrome-flags=--headless=new --no-sandbox --disable-gpu",
            f"--only-categories={','.join(CATEGORIES)}", "--max-wait-for-load=45000",
        ]
        failure = ""
        for _ in range(2):
            try:
                done = subprocess.run(command, env=env, capture_output=True, text=True, timeout=timeout)
                if out.is_file():
                    result = parse_report(page, json.loads(out.read_text(encoding="utf-8")))
                    if not result.error:
                        return result
                    failure = result.error
                else:
                    failure = (done.stderr.strip().splitlines() or ["no report produced"])[-1]
            except subprocess.TimeoutExpired:
                failure = f"timed out after {timeout}s"
            except (OSError, json.JSONDecodeError) as exc:
                failure = type(exc).__name__
        return LighthouseResult(page=page, error=redact(failure)[:300])


def median_result(results: list[LighthouseResult]) -> LighthouseResult:
    """Return the real run with the median performance score; numbers are never averaged."""
    good = [r for r in results if not r.error and r.scores.get("performance") is not None]
    if not good:
        return results[-1]
    good.sort(key=lambda r: r.scores["performance"] or 0)
    chosen = good[(len(good) - 1) // 2]
    return chosen.model_copy(update={"runs": len(good)})


def performance_findings(
    target: str, url: str, result: LighthouseResult, history: list[int], limits: Thresholds
) -> list[Finding]:
    """`history` holds earlier performance scores for this page, oldest first."""
    if result.error:
        return []
    findings: list[Finding] = []
    source = f"Lighthouse {result.version}, mobile emulation, median of {result.runs} run(s)"
    checks: tuple[tuple[str, str, float, str, str], ...] = (
        ("lcp_ms", "slow-lcp", limits.lcp_ms, "Largest Contentful Paint is poor",
         "Prioritise the largest element: compress it, preload it, and cut render-blocking assets."),
        ("cls", "layout-shift", limits.cls, "Cumulative Layout Shift is poor",
         "Reserve space for images, ads and late content with explicit dimensions."),
        ("tbt_ms", "blocking-time", limits.tbt_ms, "Total Blocking Time is high",
         "Split long JavaScript tasks and defer non-essential scripts."),
    )
    for key, rule, limit, title, fix in checks:
        value = result.metrics.get(key)
        if value is not None and value > limit:
            severity: Severity = "serious" if value > limit * 1.5 else "moderate"
            findings.append(make_finding(
                target, "performance", rule, f"{title} on {result.page}", severity, result.page, url,
                [("lighthouse", f"{key} = {value:g} (threshold {limit:g})"), ("source", source)],
                fix, key=rule,
            ))
    score = result.scores.get("performance")
    recent = history[-5:]
    if score is not None and len(recent) >= 2:
        baseline = sorted(recent)[len(recent) // 2]
        if baseline - score >= limits.performance_drop:
            findings.append(make_finding(
                target, "performance", "performance-regression",
                f"Performance score regressed on {result.page}", "serious", result.page, url,
                [("lighthouse", f"Score {score}; median of previous {len(recent)} runs was {baseline}"),
                 ("source", source)],
                "Compare the last deployments for new scripts, images or blocking resources.",
                key="performance-regression",
            ))
    return findings
