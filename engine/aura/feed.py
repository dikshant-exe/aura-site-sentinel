"""RSS feed of events for live targets. Demo targets never appear."""

from __future__ import annotations

from datetime import datetime
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape

from .models import Events, Run
from .util import atomic_write


def _date(value: str) -> str:
    try:
        return format_datetime(datetime.fromisoformat(value))
    except ValueError:
        return value


def build_feed(run: Run, events: Events, site_url: str) -> str:
    live = {t.id for t in run.targets if t.kind == "live"}
    base = site_url.rstrip("/")
    items = []
    for e in [e for e in events.events if e.target in live][:50]:
        link = f"{base}/#/findings?f={e.finding_id}" if e.finding_id else f"{base}/#/activity"
        items.append(
            f"<item><title>{escape(e.type + ': ' + e.title)}</title><link>{escape(link)}</link>"
            f"<guid isPermaLink=\"false\">{escape(f'{e.run_id}:{e.type}:{e.finding_id or e.title}')}</guid>"
            f"<pubDate>{escape(_date(e.at))}</pubDate></item>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
        f"<title>AURA activity</title><link>{escape(base)}/</link>"
        "<description>New, resolved and recurring findings on monitored websites.</description>"
        + "".join(items) + "</channel></rss>\n"
    )


def write_feed(data: Path, site_url: str) -> Path:
    run = Run.model_validate_json((data / "latest.json").read_text(encoding="utf-8"))
    events = Events.model_validate_json((data / "events.json").read_text(encoding="utf-8"))
    out = data / "feed.xml"
    atomic_write(out, build_feed(run, events, site_url))
    return out
