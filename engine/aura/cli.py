"""Command line: aura scan | issues | schema | validate."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from pydantic import BaseModel

from .config import Config, load_config
from .github import github_api, sync_issues
from .history import History
from .log import log
from .models import Events, Index, Run, State
from .notify import notify as notify_run
from .pipeline import run_pipeline
from .util import atomic_write

MODELS: dict[str, type[BaseModel]] = {
    "run": Run, "index": Index, "state": State, "events": Events, "config": Config,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aura", description="Autonomous Web Quality & Repair Intelligence")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="repository root")
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan", help="test configured websites")
    scan.add_argument("--config", type=Path, default=Path("config/aura.json"))
    scan.add_argument("--data", type=Path, default=Path("data"))
    scan.add_argument("--target", action="append", help="only scan this target id")
    issues = sub.add_parser("issues", help="open GitHub issues for verified critical findings")
    issues.add_argument("--config", type=Path, default=Path("config/aura.json"))
    issues.add_argument("--data", type=Path, default=Path("data"))
    notify = sub.add_parser("notify", help="send a webhook alert for new critical problems")
    notify.add_argument("--data", type=Path, default=Path("data"))
    feed = sub.add_parser("feed", help="write an RSS feed of activity")
    feed.add_argument("--data", type=Path, default=Path("data"))
    feed.add_argument("--site-url", default=os.environ.get("SITE_URL", "http://localhost:8000/"))
    schema = sub.add_parser("schema", help="write JSON Schemas")
    schema.add_argument("--out", type=Path, default=Path("schemas"))
    validate = sub.add_parser("validate", help="validate stored history against the schemas")
    validate.add_argument("--data", type=Path, default=Path("data"))
    args = parser.parse_args(argv)
    root: Path = args.root.resolve()

    if args.command == "schema":
        for name, model in MODELS.items():
            atomic_write(root / args.out / f"{name}.schema.json",
                         json.dumps(model.model_json_schema(), indent=2, sort_keys=True) + "\n")
        return 0

    if args.command == "validate":
        data = root / args.data
        files: list[tuple[Path, type[BaseModel]]] = [
            (data / "index.json", Index), (data / "state.json", State),
            (data / "events.json", Events), (data / "latest.json", Run),
        ]
        files += [(p, Run) for p in sorted((data / "runs").glob("*.json"))]
        for path, kind in files:
            kind.model_validate_json(path.read_text(encoding="utf-8"))
        print(f"{len(files)} history files are valid")
        return 0

    if args.command == "feed":
        from .feed import write_feed

        print(write_feed(args.data, args.site_url))
        return 0
    if args.command == "notify":
        url = os.environ.get("AURA_WEBHOOK_URL", "")
        if not url:
            log("notify.skipped", reason="AURA_WEBHOOK_URL is not set")
            return 0
        latest = Run.model_validate_json((root / args.data / "latest.json").read_text(encoding="utf-8"))
        notify_run(latest, url)
        return 0

    config = load_config(root / args.config)
    data = root / args.data

    if args.command == "scan":
        run = run_pipeline(root, data, config, only=set(args.target) if args.target else None)
        summary = (data / "report.md").read_text(encoding="utf-8")
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as handle:
                handle.write(summary)
        print(summary)
        # Findings are results, not failures. Fail only if nothing could be tested.
        return 0 if any(t.state == "scanned" for t in run.targets) else 1

    repo, token = os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GITHUB_TOKEN", "")
    if not repo or not token:
        log("issues.skipped", reason="GITHUB_REPOSITORY or GITHUB_TOKEN missing")
        return 0
    history = History(data)
    run = Run.model_validate_json((data / "latest.json").read_text(encoding="utf-8"))
    allowed = {t.id for t in config.targets if t.create_issues}
    created = sync_issues(run, history, github_api(repo, token), allowed)
    history.flush()
    serialised = run.model_dump_json(indent=1)
    atomic_write(data / "latest.json", serialised)
    atomic_write(data / "runs" / f"{run.run_id}.json", serialised)
    log("issues.synced", created=created)
    return 0


if __name__ == "__main__":
    sys.exit(main())
