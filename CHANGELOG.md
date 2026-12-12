# Changelog

## 1.4.1 - 2026-12-12
- "Copy fix prompt" button on every finding; How to use page; plain-language AI errors

## 1.4.0 - 2026-12-12
- Security headers and redirect chains are checked on every crawled page
- DNS-rebinding detection: a live target that makes the browser connect to a private address is reported
- Per-target scan time limit (`max_seconds`)
- Trust observations: privacy/terms links, trackers, consent notice, weak alt text, vague link text
- Third-party host inventory with change events
- Findings close when their page returns 404 or 410
- Data schema migrations; newer data is refused instead of overwritten
- AI: visitor impact, token counts, confidence cap, replies containing links not in the evidence are rejected
- Compare Runs page, RSS feed, "why it matters" on every finding
- The built site is smoke tested before it replaces the live site

## 1.3.0 - 2026-12-12
- SEO checks, accepted-findings list with reasons and expiry, webhook alerts, status badge

## 1.2.0 - 2026-12-12
- All Findings page: search, severity/category/status filters, CSV export, shareable links to a single finding
- Light, dark and system themes; print-friendly layout; `/` shortcut to search
- "Add your website" generator for the configuration block
- Warning when results are more than 36 hours old; download of the latest run as JSON

## 1.1.0 - 2026-12-11
- Landing, privacy, terms, accessibility and 404 pages
- SEO and social sharing metadata, web app manifest and icons
- Passive security checks, AI model fallback, median Lighthouse, finding search and CSV export
- CodeQL scanning and Dependabot

## 1.0.0 - 2026-12-11
- First release: testing engine, history, AI diagnosis, dashboard and workflows
