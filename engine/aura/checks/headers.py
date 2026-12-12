"""Passive security checks on the response the browser already received. No probing or attacks."""

from __future__ import annotations

from collections.abc import Mapping

from ..models import Finding, Severity
from ..util import make_finding


def header_findings(
    target: str, url: str, headers: Mapping[str, str], cookies: list[str], meta_csp: str,
    insecure: list[str], *, https: bool, page: str = "/",
) -> list[Finding]:
    """`cookies` are raw Set-Cookie values; only cookie names are ever recorded."""
    found: list[Finding] = []

    def add(rule: str, title: str, severity: Severity, evidence: list[str], fix: str) -> None:
        found.append(make_finding(
            target, "security", rule, title, severity, page, url, [("header", e) for e in evidence], fix,
            key=rule, verified=True,
        ))

    csp = headers.get("content-security-policy", "")
    if not csp and not meta_csp:
        add("missing-csp", "No Content-Security-Policy", "moderate",
            ["No CSP response header or meta tag"],
            "Add a Content-Security-Policy that only allows the sources the site needs.")
    if https and "strict-transport-security" not in headers:
        add("missing-hsts", "HTTPS is not enforced with HSTS", "moderate",
            ["Strict-Transport-Security header is absent"],
            "Send Strict-Transport-Security: max-age=31536000.")
    if headers.get("x-content-type-options", "").strip().lower() != "nosniff":
        add("missing-nosniff", "MIME type sniffing is not disabled", "minor",
            ["X-Content-Type-Options: nosniff is absent"], "Send X-Content-Type-Options: nosniff.")
    if "frame-ancestors" not in csp and "x-frame-options" not in headers:
        add("missing-frame-protection", "Page can be framed by other sites", "minor",
            ["Neither CSP frame-ancestors nor X-Frame-Options is set"],
            "Send frame-ancestors 'self' in a CSP header. A meta tag cannot set it, and some static "
            "hosts, including GitHub Pages, do not allow custom headers.")
    if "referrer-policy" not in headers:
        add("missing-referrer-policy", "No Referrer-Policy header", "minor",
            ["Referrer-Policy header is absent"], "Send Referrer-Policy: strict-origin-when-cross-origin.")
    weak = []
    for cookie in cookies:
        name = cookie.split("=", 1)[0].strip()[:60]
        flags = {part.strip().split("=")[0].lower() for part in cookie.split(";")[1:]}
        required = ["httponly", "samesite", *(["secure"] if https else [])]
        missing = [flag for flag in required if flag not in flags]
        if missing:
            weak.append(f"Cookie {name} is missing: {', '.join(missing)}")
    if weak:
        add("weak-cookie", "Cookies lack protective attributes", "moderate", weak[:5],
            "Set Secure, HttpOnly and SameSite unless a script must read the cookie.")
    if https and insecure:
        add("mixed-content", "HTTPS page references insecure HTTP resources", "serious",
            [f"Insecure resource: {item}" for item in insecure[:5]], "Load every resource over HTTPS.")
    return found
