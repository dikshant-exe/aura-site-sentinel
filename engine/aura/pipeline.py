"""One monitoring run: test, remember, diagnose, persist."""

from __future__ import annotations

import contextlib
import os
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urljoin

from playwright.sync_api import Browser, sync_playwright

from .ai import Diagnoser
from .checks.accessibility import load_axe
from .checks.browser import crawl, status_of
from .checks.lighthouse import median_result, performance_findings, run_lighthouse
from .checks.tls import inspect_tls, tls_findings
from .checks.visual import visual_check
from .config import Config, Target
from .history import History
from .log import log
from .models import Run, TargetRun
from .report import markdown
from .security import redact
from .server import serve
from .suppress import apply_ignores
from .util import atomic_write, now

DEMO_ORIGIN = "demo://fixtures/"


@contextlib.contextmanager
def target_base(root: Path, target: Target) -> Iterator[str]:
    if target.kind == "demo":
        with serve(root / target.fixture_dir) as url:
            yield url
    else:
        yield target.resolved_url()


def not_deployed_yet(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=20):  # noqa: S310
            return False
    except urllib.error.HTTPError as exc:
        return exc.code == 404
    except OSError:
        return False


def find_removed(
    browser: Browser, history: History, target: Target, base: str, crawled: set[str]
) -> set[str]:
    """Pages with open findings that were not visited and now answer 404 or 410."""
    candidates = history.open_pages(target.id) - crawled - {"TLS"}
    if not candidates:
        return set()
    context = browser.new_context()
    try:
        live = target.kind == "live"
        return {
            page for page in candidates
            if status_of(context.request, urljoin(base, page.lstrip("/")), public_only=live) in (404, 410)
        }
    finally:
        context.close()


def scan_target(
    root: Path, data_dir: Path, config: Config, target: Target, history: History,
    browser: Browser, chrome: str, base: str, axe: str,
) -> tuple[TargetRun, set[str], set[str]]:
    display = DEMO_ORIGIN if target.kind == "demo" else ""

    def shown(text: str) -> str:
        return text.replace(base, display) if display else text

    result = TargetRun(id=target.id, name=target.name, kind=target.kind, base_url=shown(base))
    crawled = crawl(browser, target, base, shown, axe, delay=0.05 if display else 0.5)
    result.pages, result.findings, result.errors = crawled.pages, crawled.findings, crawled.errors
    result.third_parties = crawled.third_parties
    result.available = any(p.ok for p in crawled.pages)
    gone = find_removed(browser, history, target, base, {p.path for p in crawled.pages})
    completed = crawled.completed

    result.tls = inspect_tls(base)
    if display:
        result.tls.host = ""
    result.findings += tls_findings(target.id, shown(base), result.tls, config.thresholds.tls_expiry_days)
    if crawled.security_checked and (not result.tls.applicable or result.tls.valid is not None):
        completed.add("security:TLS")

    for path, url in list(crawled.urls.items())[: target.lighthouse_pages]:
        measured = median_result(
            [run_lighthouse(root, chrome, url, path) for _ in range(target.lighthouse_runs)]
        )
        result.lighthouse.append(measured)
        if measured.error:
            result.errors.append(f"lighthouse failed on {path}: {measured.error}")
            continue
        completed.add(f"performance:{path}")
        result.findings += performance_findings(
            target.id, shown(url), measured, history.performance_history(target.id, path),
            config.thresholds,
        )

    for path, url in crawled.urls.items():
        result.visual += visual_check(
            browser, data_dir, target.id, path, url, target.mask_selectors,
            config.thresholds.visual_change_ratio, target.kind == "live",
        )
    today = datetime.now(UTC).date()
    result.findings, result.suppressed = apply_ignores(result.findings, target.ignore, today)
    result.errors = [redact(shown(e)) for e in result.errors]
    return result, completed, gone


def run_pipeline(
    root: Path, data_dir: Path, config: Config, diagnoser: Diagnoser | None = None,
    only: set[str] | None = None,
) -> Run:
    data_dir.mkdir(parents=True, exist_ok=True)
    history = History(data_dir)
    diagnoser = diagnoser or Diagnoser(config.ai)
    started = datetime.now(UTC)
    repo, server = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_SERVER_URL")
    actions_id = os.environ.get("GITHUB_RUN_ID", "")
    run = Run(
        run_id=started.strftime("%Y%m%dT%H%M%S%fZ")[:-4] + "Z",
        started_at=now(),
        trigger=os.environ.get("GITHUB_EVENT_NAME", "local"),
        commit=os.environ.get("GITHUB_SHA", "")[:12],
        run_url=f"{server}/{repo}/actions/runs/{actions_id}" if repo and server and actions_id else "",
    )
    axe = load_axe(root)
    with sync_playwright() as playwright:
        chrome = playwright.chromium.executable_path
        browser = playwright.chromium.launch()
        try:
            for target in config.targets:
                if only and target.id not in only:
                    continue
                clock = time.monotonic()
                try:
                    with target_base(root, target) as base:
                        skip = ""
                        if not base:
                            skip = f"no URL: set {target.url_env}"
                        elif (target.wait_until_deployed and not history.has_scanned(target.id)
                              and not_deployed_yet(base)):
                            skip = "the site was not online when this run started; the next run will scan it"
                        if skip:
                            run.targets.append(TargetRun(
                                id=target.id, name=target.name, kind=target.kind, base_url=base,
                                state="skipped", note=skip,
                            ))
                            continue
                        result, completed, gone = scan_target(
                            root, data_dir, config, target, history, browser, chrome, base, axe
                        )
                except Exception as exc:  # one broken target must not lose the others
                    message = redact(f"{type(exc).__name__}: {str(exc).splitlines()[0] if str(exc) else ''}")
                    log("target.failed", "error", target=target.id, reason=message)
                    run.targets.append(TargetRun(
                        id=target.id, name=target.name, kind=target.kind, base_url="",
                        state="skipped", note=f"scan failed: {message}", errors=[message],
                    ))
                    continue
                history.reconcile(result, completed, run.run_id, now())
                history.resolve_removed(result, gone, run.run_id, now())
                if "health:/" in completed:
                    history.track_dependencies(result, run.run_id, now())
                history.carried_over(result, completed)
                run.targets.append(result)
                log("target.scanned", target=target.id, findings=len(result.findings),
                    seconds=round(time.monotonic() - clock))
        finally:
            browser.close()

    run.ai = diagnoser.diagnose_all(
        [f for t in run.targets for f in t.findings], history.diagnosis_cache()
    )
    for item in run.targets:
        if item.state == "scanned":
            history.remember(item)
    run.finished_at = now()
    history.save(run, config.history_limit)
    atomic_write(data_dir / "report.md", markdown(run))
    return run
