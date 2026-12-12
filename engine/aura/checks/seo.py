"""Deterministic SEO checks from the rendered DOM and the site's robots.txt and sitemap.xml."""

from __future__ import annotations

from collections.abc import Callable
from urllib.parse import urljoin

from ..models import Finding, Severity
from ..util import make_finding

SEO_JS = """() => {
  const meta = n => document.querySelector(`meta[name="${n}" i]`)?.content?.trim() || '';
  const og = p => document.querySelector(`meta[property="${p}"]`)?.content?.trim() || '';
  return { title: document.title.trim(), description: meta('description'),
    robots: meta('robots').toLowerCase(),
    h1: document.querySelectorAll('h1').length, canonical: !!document.querySelector('link[rel="canonical"]'),
    og: ['og:title', 'og:description', 'og:image'].filter(p => !og(p)) };
}"""


def seo_findings(target: str, page: str, url: str, info: dict[str, object]) -> list[Finding]:
    found: list[Finding] = []

    def add(rule: str, title: str, severity: Severity, evidence: str, fix: str) -> None:
        found.append(make_finding(target, "seo", rule, f"{title} ({page})", severity, page, url,
                                  [("dom", evidence)], fix, key=rule, verified=True))

    title = str(info["title"])
    if not title:
        add("missing-title", "Page has no title", "serious", "document.title is empty",
            "Add a unique, descriptive <title> of about 10 to 60 characters.")
    elif not 10 <= len(title) <= 70:
        add("title-length", "Page title length is poor", "minor", f"Title has {len(title)} characters",
            "Aim for roughly 10 to 60 characters so it is not truncated in search results.")
    if not info["description"]:
        add("missing-meta-description", "No meta description", "moderate",
            'meta[name="description"] is absent or empty',
            "Add a 50 to 160 character description that summarises the page.")
    h1 = int(str(info["h1"]))
    if h1 == 0:
        add("missing-h1", "Page has no h1 heading", "moderate", "No <h1> element", "Add one clear <h1>.")
    elif h1 > 1:
        add("multiple-h1", "Page has several h1 headings", "minor", f"{h1} <h1> elements",
            "Use a single <h1> and <h2>/<h3> for sections.")
    if "noindex" in str(info["robots"]):
        add("noindex", "Page asks search engines not to index it", "moderate",
            f'meta robots = "{info["robots"]}"', "Remove noindex if this page should appear in search.")
    if not info["canonical"]:
        add("missing-canonical", "No canonical link", "minor", 'link[rel="canonical"] is absent',
            "Add a canonical link to the preferred absolute URL.")
    missing_og = info["og"]
    if isinstance(missing_og, list) and missing_og:
        add("missing-open-graph", "Social sharing tags are incomplete", "minor",
            f"Missing: {', '.join(map(str, missing_og))}",
            "Add Open Graph tags so shared links show a preview.")
    return found


def site_findings(
    target: str, base: str, shown: Callable[[str], str], status_of: Callable[[str], int]
) -> list[Finding]:
    """`status_of` returns an HTTP status, or 0 when unknown; unknown is never reported."""
    found = []
    for name, rule in (("robots.txt", "missing-robots-txt"), ("sitemap.xml", "missing-sitemap")):
        url = urljoin(base, name)
        code = status_of(url)
        if code >= 400:
            found.append(make_finding(
                target, "seo", rule, f"{name} is missing", "minor", "/", shown(url),
                [("http", f"{shown(url)} returned HTTP {code}")],
                f"Publish a {name} so search engines can find the site.", key=rule, verified=True,
            ))
    return found
