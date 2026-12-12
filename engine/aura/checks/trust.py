"""Observations about trust signals. Items marked manual need a person to confirm; none is legal advice."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit

from ..models import Finding, ThirdParty
from ..security import strip_query
from ..util import make_finding

TRUST_JS = """() => ({
  links: [...document.querySelectorAll('a[href]')].slice(0, 300).map(a => ({
    text: (a.innerText || a.getAttribute('aria-label') || '').trim().slice(0, 80), href: a.href })),
  imgs: [...document.images].slice(0, 100).map(i => ({ src: i.currentSrc || i.src, alt: i.getAttribute('alt') })),
  forms: document.querySelectorAll('form').length,
  consent: !!document.querySelector(
    '[id*="cookie" i],[class*="cookie" i],[id*="consent" i],[class*="consent" i],[aria-label*="cookie" i]'),
})"""

TRACKERS = (
    "google-analytics.com", "googletagmanager.com", "doubleclick.net", "facebook.net", "facebook.com",
    "hotjar.com", "clarity.ms", "segment.com", "segment.io", "mixpanel.com", "tiktok.com", "licdn.com",
    "ads-twitter.com", "fullstory.com", "heap.io", "amplitude.com", "criteo.com", "taboola.com",
)
GENERIC_ALT = {"image", "photo", "picture", "img", "graphic", "logo", "banner", "icon", "untitled", "placeholder"}
VAGUE_LINKS = {"click here", "here", "read more", "more", "learn more", "link", "this", "details"}
POLICY = {"privacy": re.compile(r"privacy", re.I), "terms": re.compile(r"terms|conditions", re.I)}


def is_tracker(host: str) -> bool:
    return any(host == t or host.endswith("." + t) for t in TRACKERS)


def is_weak_alt(alt: str) -> bool:
    text = alt.strip().lower()
    return bool(text) and (
        text in GENERIC_ALT
        or bool(re.search(r"\.(jpe?g|png|gif|webp|svg|avif)$", text))
        or bool(re.match(r"^(img|dsc|image|photo|screenshot)[-_ ]?\d+", text))
        or len(text) > 125
    )


def page_findings(
    target: str, page: str, url: str, info: dict[str, Any], shown: Callable[[str], str] = str
) -> list[Finding]:
    found: list[Finding] = []
    weak = [
        f'{shown(strip_query(i["src"])).rsplit("/", 1)[-1][:60]} has alt text "{i["alt"][:80]}"'
        for i in info["imgs"] if i["alt"] is not None and is_weak_alt(i["alt"])
    ]
    if weak:
        found.append(make_finding(
            target, "accessibility", "weak-alt-text", f"Images have unhelpful alt text ({page})", "minor",
            page, url, [("dom", w) for w in weak[:5]],
            "Describe what the image shows or why it matters. Use alt=\"\" only for purely decorative images.",
            key="weak-alt-text", verified=True,
            why="Screen reader users hear a filename or a generic word instead of the image's meaning.",
        ))
    vague = [f'"{x["text"]}" links to {shown(strip_query(x["href"]))}' for x in info["links"]
             if x["text"].strip().lower() in VAGUE_LINKS]
    if vague:
        found.append(make_finding(
            target, "accessibility", "vague-link-text", f"Links do not say where they go ({page})", "minor",
            page, url, [("dom", v) for v in vague[:5]],
            "Make link text describe its destination, for example \"Read the privacy policy\".",
            key="vague-link-text", verified=True,
            why="People who list links with a screen reader hear several identical, meaningless entries.",
        ))
    return found


def _first_policy_link(links: list[dict[str, str]], kind: str) -> str:
    for link in links:
        if not link["href"].startswith(("http://", "https://")):
            continue
        if POLICY[kind].search(link["text"]) or POLICY[kind].search(urlsplit(link["href"]).path):
            return link["href"]
    return ""


def finalize(
    target: str, base: str, shown: Callable[[str], str], info: dict[str, Any] | None, consent: bool,
    forms: int, third: dict[str, set[str]], lookup: Callable[[str], int],
) -> tuple[list[Finding], list[ThirdParty]]:
    """Site-level observations, run once after every page has been visited."""
    dependencies = [
        ThirdParty(host=h, tracker=is_tracker(h), pages=sorted(p)[:20]) for h, p in sorted(third.items())
    ]
    trackers = [d for d in dependencies if d.tracker]
    found: list[Finding] = []
    where = shown(base)
    if info is not None:
        privacy = _first_policy_link(info["links"], "privacy")
        for kind in ("privacy", "terms"):
            href = _first_policy_link(info["links"], kind)
            code = lookup(href) if href else 0
            if code >= 400:
                found.append(make_finding(
                    target, "trust", "broken-policy-link", f"The {kind} link is broken", "serious", "/", where,
                    [("link", f"{shown(strip_query(href))} returned HTTP {code}")],
                    f"Restore the {kind} page or update the link.", key=kind, verified=True,
                    why="Visitors cannot read how their information is handled or the rules of the site.",
                ))
        if not privacy and (forms or trackers):
            reason = "forms that collect information" if forms else "third-party trackers"
            found.append(make_finding(
                target, "trust", "missing-privacy-policy", "No privacy policy link found on the home page",
                "moderate", "/", where, [("dom", f"No link with 'privacy' in its text or address; the site has {reason}")],
                "Publish a privacy policy and link to it from every page footer. Ask a qualified adviser what "
                "your jurisdiction requires.", key="privacy", manual=True,
                why="Visitors cannot see what happens to the information they enter. Many jurisdictions "
                "expect a privacy notice. This is an observation, not legal advice.",
            ))
    if trackers and not consent:
        found.append(make_finding(
            target, "trust", "trackers-without-consent-ui", "Trackers found but no cookie or consent notice detected",
            "moderate", "/", where,
            [("network", "Tracker hosts: " + ", ".join(d.host for d in trackers[:6])),
             ("dom", "No element with cookie or consent in its id, class or label")],
            "Check whether these trackers need visitor consent where you operate, and add a consent "
            "choice or remove them.", key="consent", manual=True,
            why="Some jurisdictions, for example the EU and UK, require consent before non-essential "
            "tracking. The scanner cannot see consent shown in ways it does not recognise.",
        ))
    return found, dependencies
