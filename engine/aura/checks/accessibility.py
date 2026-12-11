"""Accessibility: axe-core rules plus real keyboard traversal."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from playwright.sync_api import Page

from ..models import Finding, Severity
from ..util import make_finding

_IMPACT: dict[str, Severity] = {
    "critical": "critical", "serious": "serious", "moderate": "moderate", "minor": "minor",
}


def load_axe(root: Path) -> str:
    path = root / "node_modules" / "axe-core" / "axe.min.js"
    if not path.is_file():
        raise FileNotFoundError("axe-core is not installed; run `npm ci`")
    return path.read_text(encoding="utf-8")


def axe_findings(target: str, page_path: str, url: str, violations: list[dict[str, Any]]) -> list[Finding]:
    findings = []
    for violation in violations:
        nodes = violation.get("nodes", [])
        evidence = [
            ("axe", f"{' '.join(map(str, n.get('target', [])))} | {n.get('html', '')[:200]} | "
                    f"{' '.join(n.get('failureSummary', '').split())}")
            for n in nodes[:5]
        ]
        evidence.append(("count", f"{len(nodes)} affected element(s) for rule {violation['id']}"))
        findings.append(
            make_finding(
                target, "accessibility", violation["id"], violation.get("help", violation["id"]),
                _IMPACT.get(violation.get("impact") or "minor", "minor"), page_path, url, evidence,
                violation.get("description", "See the rule documentation."),
                selector=" ".join(map(str, nodes[0].get("target", []))) if nodes else "",
                key=violation["id"], help_url=violation.get("helpUrl", ""), verified=True,
            )
        )
    return findings


def run_axe(page: Page, axe_source: str) -> list[dict[str, Any]]:
    # evaluate() is not subject to the page's Content-Security-Policy, unlike injected <script> tags.
    page.evaluate(axe_source + "\n;void 0")
    return list(page.evaluate("async () => (await axe.run(document)).violations"))


_STATIC_KEYBOARD = """() => {
  const path = el => el.id ? '#' + el.id :
    el.tagName.toLowerCase() + (el.classList.length ? '.' + el.classList[0] : '');
  const focusable = 'a[href],button,input,select,textarea,summary,[tabindex]';
  return {
    unreachable: [...document.querySelectorAll('[onclick]')]
      .filter(e => !e.matches(focusable) && !e.closest('a[href],button')).slice(0, 5).map(path),
    count: [...document.querySelectorAll(focusable)].filter(e => e.getClientRects().length).length,
  };
}"""

_FOCUSED = """() => {
  const el = document.activeElement;
  if (!el || el === document.body) return null;
  if (!el.dataset.auraKb) el.dataset.auraKb = String(Math.random()).slice(2);
  const s = getComputedStyle(el);
  const visible = (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0) || s.boxShadow !== 'none';
  return { key: el.dataset.auraKb, visible, name: el.id ? '#' + el.id : el.tagName.toLowerCase() };
}"""


def keyboard_findings(target: str, page_path: str, url: str, page: Page, max_tabs: int = 30) -> list[Finding]:
    info = page.evaluate(_STATIC_KEYBOARD)
    findings: list[Finding] = []
    if info["unreachable"]:
        findings.append(make_finding(
            target, "accessibility", "keyboard-unreachable",
            "Clickable elements cannot be reached by keyboard",
            "serious", page_path, url,
            [("dom", f"{s} has an onclick handler but is not focusable") for s in info["unreachable"]],
            'Use a <button> or <a href>, or add tabindex="0" with key handling and a role.',
            key="keyboard-unreachable", selector=info["unreachable"][0], verified=True,
        ))

    seen: set[str] = set()
    hidden: list[str] = []
    last, repeats = "", 0
    for _ in range(min(max_tabs, info["count"] + 3)):
        page.keyboard.press("Tab")
        focused = page.evaluate(_FOCUSED)
        if not focused:
            last, repeats = "", 0
            continue
        repeats = repeats + 1 if focused["key"] == last else 0
        last = focused["key"]
        if repeats >= 3 and info["count"] > 1:
            findings.append(make_finding(
                target, "accessibility", "keyboard-trap", "Keyboard focus is trapped", "critical",
                page_path, url, [("keyboard", f"Focus stayed on {focused['name']} for 4 Tab presses")],
                "Let Tab and Shift+Tab move focus away from every component.",
                key="keyboard-trap", verified=True,
            ))
            break
        if focused["key"] not in seen and not focused["visible"]:
            hidden.append(focused["name"])
        seen.add(focused["key"])
    if hidden:
        findings.append(make_finding(
            target, "accessibility", "focus-not-visible", "Focused elements show no visible indicator",
            "moderate", page_path, url,
            [("keyboard", f"{name} had no outline or box-shadow while focused") for name in hidden[:5]],
            "Add a clear :focus-visible style. This is a heuristic; confirm by hand.",
            key="focus-not-visible",
        ))
    return findings
