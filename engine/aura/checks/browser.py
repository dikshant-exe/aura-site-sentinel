"""Real-browser health crawl: availability, errors, resources, links, mobile rendering."""

from __future__ import annotations

import contextlib
import ipaddress
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from typing import Any
from urllib.parse import urljoin, urlsplit

from playwright.sync_api import (
    APIRequestContext,
    Browser,
    BrowserContext,
    ConsoleMessage,
    Page,
    Request,
    Response,
    Route,
)
from playwright.sync_api import Error as PlaywrightError

from ..config import Target
from ..log import log
from ..models import Finding, PageResult, ThirdParty
from ..security import UnsafeURLError, strip_query, validate_url
from ..util import make_finding, stable
from .accessibility import axe_findings, keyboard_findings, run_axe
from .headers import header_findings
from .seo import SEO_JS, seo_findings, site_findings
from .trust import TRUST_JS, finalize, page_findings

NAV_TIMEOUT = 30_000
Shown = Callable[[str], str]


@dataclass
class CrawlResult:
    pages: list[PageResult] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    completed: set[str] = field(default_factory=set)  # "category:page" scopes that really ran
    urls: dict[str, str] = field(default_factory=dict)  # page path -> real URL of loaded pages
    errors: list[str] = field(default_factory=list)
    security_checked: bool = False
    third: dict[str, set[str]] = field(default_factory=dict)
    third_parties: list[ThirdParty] = field(default_factory=list)
    base_info: dict[str, Any] | None = None
    consent: bool = False
    forms: int = 0


def base_dir(base: str) -> str:
    return (urlsplit(base).path or "/").rsplit("/", 1)[0] + "/"


def page_path(base: str, url: str) -> str:
    path, prefix = urlsplit(url).path or "/", base_dir(base)
    return "/" + path[len(prefix):] if path.startswith(prefix) else path


def canonical(url: str) -> str:
    """Treat /dir/index.html and /dir/ as the same page."""
    return url[: -len("index.html")] if urlsplit(url).path.endswith("/index.html") else url


def in_scope(base: str, url: str) -> bool:
    a, b = urlsplit(base), urlsplit(url)
    return (a.scheme, a.netloc) == (b.scheme, b.netloc) and (b.path or "/").startswith(base_dir(base))


@dataclass
class Signals:
    console: list[str] = field(default_factory=list)
    exceptions: list[str] = field(default_factory=list)
    failed: list[tuple[str, str]] = field(default_factory=list)
    hosts: set[str] = field(default_factory=set)
    private: list[str] = field(default_factory=list)


def attach(page: Page, signals: Signals, public_only: bool = False, own_host: str = "") -> None:
    def on_console(message: ConsoleMessage) -> None:
        # Resource failures are reported separately with their URL and status.
        if message.type == "error" and not message.text.startswith("Failed to load resource"):
            signals.console.append(message.text)

    def on_response(response: Response) -> None:
        if public_only:
            # Detects DNS rebinding: the connection really went to a non-public address.
            with contextlib.suppress(PlaywrightError, ValueError, KeyError, TypeError):
                address = response.server_addr()
                ip = address["ipAddress"].strip("[]").split("%")[0] if address else ""
                if ip and not ipaddress.ip_address(ip).is_global:
                    signals.private.append(urlsplit(response.url).hostname or "unknown host")
        if response.status >= 400 and not response.request.is_navigation_request():
            signals.failed.append((strip_query(response.url), f"HTTP {response.status}"))

    def on_failed(request: Request) -> None:
        reason = request.failure or "request failed"
        if "ERR_ABORTED" not in reason:
            signals.failed.append((strip_query(request.url), reason))

    def on_request(request: Request) -> None:
        host = urlsplit(request.url).hostname
        if host and host != own_host:
            signals.hosts.add(host)

    page.on("request", on_request)
    page.on("console", on_console)
    page.on("pageerror", lambda exc: signals.exceptions.append(str(exc)))
    page.on("response", on_response)
    page.on("requestfailed", on_failed)


def load(page: Page, url: str) -> tuple[Response | None, str]:
    try:
        response = page.goto(url, wait_until="load", timeout=NAV_TIMEOUT)
    except PlaywrightError as exc:
        return None, str(exc).splitlines()[0]
    with contextlib.suppress(PlaywrightError):  # long-polling pages never go idle
        page.wait_for_load_state("networkidle", timeout=5_000)
    return response, ""


def guard(context: BrowserContext) -> None:
    """Stop a scanned page from requesting private or loopback addresses."""
    verdicts: dict[str, bool] = {}

    def handle(route: Route) -> None:
        url = route.request.url
        host = urlsplit(url).netloc
        if host not in verdicts:
            try:
                validate_url(url)
                verdicts[host] = True
            except UnsafeURLError:
                verdicts[host] = False
        if verdicts[host]:
            route.continue_()
        else:
            route.abort("blockedbyclient")

    context.route("http*://**/*", handle)


def status_of(request: APIRequestContext, url: str, *, public_only: bool) -> int:
    try:
        return fetch(request, url, public_only)
    except (PlaywrightError, UnsafeURLError):
        return 0


def fetch(request: APIRequestContext, url: str, public_only: bool) -> int:
    """GET following redirects one hop at a time, so each destination can be checked."""
    status = 0
    for _ in range(6):
        if public_only:
            validate_url(url)
        response = request.get(url, timeout=15_000, max_redirects=0)
        status = response.status
        location = response.headers.get("location")
        if not (300 <= status < 400 and location):
            break
        url = urljoin(url, location)
    return status


def link_status(request: APIRequestContext, url: str, public_only: bool) -> tuple[int | None, str]:
    error = ""
    for attempt in range(2):
        try:
            status = fetch(request, url, public_only)
            if status < 500 or attempt:
                return status, ""
        except UnsafeURLError:
            return 0, "redirects to a non-public address"
        except PlaywrightError as exc:
            error = str(exc).splitlines()[0]
        time.sleep(1)
    return None, error


def crawl(
    browser: Browser, target: Target, base: str, shown: Shown, axe_source: str, delay: float = 0.3
) -> CrawlResult:
    result = CrawlResult()
    queue: deque[str] = deque([base])
    seen = {base}
    links_seen: dict[str, tuple[int | None, str]] = {}
    context = browser.new_context(viewport={"width": 1366, "height": 850})
    live = target.kind == "live"
    own_host = urlsplit(base).hostname or ""
    deadline = time.monotonic() + target.max_seconds
    if live:
        guard(context)
    try:
        while queue and len(result.pages) < target.max_pages:
            if time.monotonic() > deadline:
                result.errors.append(f"scan time limit of {target.max_seconds}s reached; pages skipped")
                break
            url = queue.popleft()
            path = page_path(base, url)
            page = context.new_page()
            signals = Signals()
            attach(page, signals, live, own_host)
            started = time.monotonic()
            response, error = load(page, url)
            if response is None or response.status >= 400:
                page.close()
                time.sleep(2)  # confirm before calling it a failure
                page, signals = context.new_page(), Signals()
                attach(page, signals, live, own_host)
                started = time.monotonic()
                response, error = load(page, url)
            elapsed = int((time.monotonic() - started) * 1000)
            status = response.status if response else None

            if response is None or response.status >= 400:
                detail = shown(error or f"HTTP {status}")
                result.pages.append(PageResult(path=path, url=shown(url), http_status=status, error=detail))
                result.findings.append(make_finding(
                    target.id, "health", "page-unavailable", f"Page {path} failed to load", "critical",
                    path, shown(url), [("navigation", detail), ("retry", "Failed on both attempts")],
                    "Check hosting, routing, DNS and recent deployments for this URL.",
                    key="page-unavailable", verified=True,
                ))
                result.completed.add(f"health:{path}")
                page.close()
                continue

            record = PageResult(path=path, url=shown(url), http_status=status, load_ms=elapsed, ok=True)
            result.pages.append(record)
            result.urls[path] = url
            health_ok = False
            check_redirects(result, target, path, url, shown, response)
            try:
                check_headers(result, target, path, url, shown, page, response)
            except PlaywrightError as exc:
                result.errors.append(f"security headers check failed on {path}: {str(exc).splitlines()[0]}")
            for host in signals.hosts:
                result.third.setdefault(host, set()).add(path)
            try:
                record.title = page.title()[:200]
                links = inspect_page(result, target, base, path, url, shown, page, signals)
                record.links_checked = check_links(
                    result, context.request, target, base, path, url, shown, links, links_seen, delay
                )
                health_ok = True
                for link in map(canonical, links):
                    relative = page_path(base, link).lstrip("/")
                    excluded = any(relative.startswith(e) for e in target.exclude_paths)
                    status_seen = links_seen.get(link) or links_seen.get(link + "index.html") or (None, "")
                    healthy = (status_seen[0] or 999) < 400
                    is_page = urlsplit(link).path.endswith(("/", ".html", ".htm"))
                    if in_scope(base, link) and link not in seen and not excluded and healthy and is_page:
                        seen.add(link)
                        queue.append(link)
            except PlaywrightError as exc:
                result.errors.append(f"health check failed on {path}: {str(exc).splitlines()[0]}")
            try:
                result.findings += axe_findings(target.id, path, shown(url), run_axe(page, axe_source))
                result.findings += keyboard_findings(target.id, path, shown(url), page)
                result.completed.add(f"accessibility:{path}")
            except PlaywrightError as exc:
                result.errors.append(f"accessibility check failed on {path}: {str(exc).splitlines()[0]}")
            try:
                info = page.evaluate(TRUST_JS)
                result.findings += page_findings(target.id, path, shown(url), info, shown)
                result.forms += int(info["forms"])
                result.consent = result.consent or bool(info["consent"])
                if url == base:
                    result.base_info = info
                result.completed.add(f"trust:{path}")
            except PlaywrightError as exc:
                result.errors.append(f"trust check failed on {path}: {str(exc).splitlines()[0]}")
            try:
                result.findings += seo_findings(target.id, path, shown(url), page.evaluate(SEO_JS))
                if url == base:
                    lookup = partial(status_of, context.request, public_only=target.kind == "live")
                    result.findings += site_findings(target.id, base, shown, lookup)
                result.completed.add(f"seo:{path}")
            except PlaywrightError as exc:
                result.errors.append(f"seo check failed on {path}: {str(exc).splitlines()[0]}")
            page.close()
            try:
                result.findings += mobile_check(browser, target, path, url, shown)
                if health_ok:
                    result.completed.add(f"health:{path}")
            except PlaywrightError as exc:
                result.errors.append(f"mobile check failed on {path}: {str(exc).splitlines()[0]}")
            log("page.checked", target=target.id, page=path, status=status)
            time.sleep(delay)
        if result.pages:
            lookup = partial(status_of, context.request, public_only=live)
            extra, result.third_parties = finalize(
                target.id, base, shown, result.base_info, result.consent, result.forms, result.third, lookup
            )
            result.findings += extra
            if result.base_info is not None:
                result.completed.add("trust:/")
    finally:
        context.close()
    return result


def check_redirects(
    result: CrawlResult, target: Target, path: str, url: str, shown: Shown, response: Response
) -> None:
    hops: list[str] = []
    request = response.request
    while request.redirected_from:
        request = request.redirected_from
        hops.append(shown(strip_query(request.url)))
    if len(hops) >= 3:
        result.findings.append(make_finding(
            target.id, "health", "redirect-chain", f"Long redirect chain for {path}", "moderate", path,
            shown(url),
            [("redirects", " -> ".join(reversed(hops)) + " -> " + shown(strip_query(url)))],
            "Link directly to the final address and collapse the redirects into one hop.",
            key="redirect-chain", verified=True,
            why="Every redirect adds delay and a chance of failure before the page appears.",
        ))


def check_headers(
    result: CrawlResult, target: Target, path: str, url: str, shown: Shown, page: Page, response: Response
) -> None:
    info = page.evaluate("""() => ({
        csp: document.querySelector('meta[http-equiv="Content-Security-Policy" i]')?.content || '',
        insecure: [...document.querySelectorAll(
            'script[src],img[src],iframe[src],link[rel=stylesheet][href]')]
          .map(e => e.getAttribute('src') || e.getAttribute('href'))
          .filter(v => v.startsWith('http://')),
    })""")
    cookies = [h["value"] for h in response.headers_array() if h["name"].lower() == "set-cookie"]
    result.findings += header_findings(
        target.id, shown(url), response.all_headers(), cookies, info["csp"], info["insecure"],
        https=url.startswith("https://"), page=path,
    )
    result.completed.add(f"security:{path}")
    result.security_checked = True


def inspect_page(
    result: CrawlResult, target: Target, base: str, path: str, url: str, shown: Shown,
    page: Page, signals: Signals,
) -> list[str]:
    for host in dict.fromkeys(signals.private):
        result.findings.append(make_finding(
            target.id, "security", "private-address-contact", f"{host} resolved to a non-public address",
            "critical", path, shown(url),
            [("network", f"The browser connected to {host} and the server address was private or internal")],
            "Check the DNS records for this host. AURA only monitors public websites.",
            key=host, verified=True,
        ))
    for kind, messages, rule, title in (
        ("exception", signals.exceptions, "js-exception", "Uncaught JavaScript exception"),
        ("console", signals.console, "console-error", "JavaScript console error"),
    ):
        for message in list(dict.fromkeys(shown(m) for m in messages))[:5]:
            result.findings.append(make_finding(
                target.id, "health", rule, f"{title} on {path}",
                "serious" if rule == "js-exception" else "moderate", path, shown(url), [(kind, message)],
                "Reproduce in browser developer tools and fix the failing script path.",
                key=stable(message)[:120], verified=True,
            ))
    for resource, reason in dict.fromkeys(signals.failed):
        same_origin = urlsplit(resource).netloc == urlsplit(base).netloc
        name = urlsplit(resource).path.rsplit("/", 1)[-1] or resource
        result.findings.append(make_finding(
            target.id, "health", "failed-resource", f"Resource failed to load: {name}",
            "serious" if same_origin else "moderate", path, shown(url),
            [("network", f"{shown(resource)} -> {reason}")],
            "Restore the file, correct its URL, or remove the reference.",
            key=urlsplit(resource).path, verified=True,
        ))
    state: dict[str, Any] = page.evaluate("""() => ({
        text: (document.body?.innerText || '').trim().length,
        media: document.querySelectorAll('img,svg,canvas,video').length,
        broken: [...document.images].filter(i => i.complete && !i.naturalWidth && i.getAttribute('src'))
                 .map(i => i.getAttribute('src')).slice(0, 10),
        links: [...document.querySelectorAll('a[href]')].map(a => a.href),
    })""")
    if not state["text"] and not state["media"]:
        result.findings.append(make_finding(
            target.id, "health", "blank-page", f"Page {path} rendered blank", "critical", path, shown(url),
            [("dom", "Body has no visible text, images, SVG, canvas or video after load")],
            "Check for a script crash or missing bundle that prevents rendering.",
            key="blank-page", verified=True,
        ))
    if state["broken"]:
        result.findings.append(make_finding(
            target.id, "health", "broken-image", f"Broken images on {path}", "serious", path, shown(url),
            [("dom", f'<img src="{src}"> did not decode') for src in state["broken"]],
            "Fix the image path or replace the corrupt file.", key="broken-image", verified=True,
        ))
    return list(dict.fromkeys(
        u.split("#")[0] for u in state["links"] if u.startswith(("http://", "https://"))
    ))


def check_links(
    result: CrawlResult, request: APIRequestContext, target: Target, base: str, path: str, url: str,
    shown: Shown, links: list[str], cache: dict[str, tuple[int | None, str]], delay: float,
) -> int:
    checked = 0
    for link in links:
        if not in_scope(base, link) or checked >= 40:
            continue  # internal links only: third-party sites are never scanned
        if link not in cache:
            cache[link] = link_status(request, link, target.kind == "live")
            time.sleep(delay / 3)
        status, error = cache[link]
        checked += 1
        if status is None or status in (404, 410) or status >= 500:
            outcome = f"HTTP {status}" if status else shown(error)
            result.findings.append(make_finding(
                target.id, "health", "broken-link", f"Broken internal link to {page_path(base, link)}",
                "serious", path, shown(url),
                [("link", f"{shown(link)} -> {outcome}"), ("source", f"Linked from {path}")],
                "Update the href, restore the page, or add a redirect.",
                key=urlsplit(link).path, verified=True,
            ))
    return checked


def mobile_check(browser: Browser, target: Target, path: str, url: str, shown: Shown) -> list[Finding]:
    context = browser.new_context(
        viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2
    )
    if target.kind == "live":
        guard(context)
    try:
        page = context.new_page()
        response, error = load(page, url)
        if response is None:
            raise PlaywrightError(error or "mobile navigation failed")
        info = page.evaluate("""() => ({
            viewport: !!document.querySelector('meta[name=viewport]'),
            width: document.documentElement.scrollWidth,
            device: screen.width,
            wide: [...document.querySelectorAll('body *')]
              .filter(e => e.getBoundingClientRect().right > screen.width + 2).slice(0, 4)
              .map(e => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') +
                        ' right edge ' + Math.round(e.getBoundingClientRect().right) + 'px'),
        })""")
    finally:
        context.close()
    findings = []
    if not info["viewport"]:
        findings.append(make_finding(
            target.id, "health", "missing-viewport", f"No mobile viewport meta tag on {path}", "serious",
            path, shown(url), [("dom", "meta[name=viewport] is absent")],
            'Add <meta name="viewport" content="width=device-width, initial-scale=1">.',
            key="missing-viewport", verified=True,
        ))
    if info["width"] > info["device"] + 2:
        findings.append(make_finding(
            target.id, "health", "horizontal-overflow", f"Page {path} overflows on a phone screen",
            "serious", path, shown(url),
            [("layout", f"Document is {info['width']}px wide on a {info['device']}px screen")]
            + [("element", w) for w in info["wide"]],
            "Replace fixed widths with max-width:100% and responsive layout rules.",
            key="horizontal-overflow", verified=True,
        ))
    return findings
