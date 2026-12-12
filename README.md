# AURA: Autonomous Web Quality & Repair Intelligence

[![Monitor and publish](https://github.com/dikshant-exe/aura-site-sentinel/actions/workflows/monitor.yml/badge.svg)](https://github.com/dikshant-exe/aura-site-sentinel/actions/workflows/monitor.yml)

AURA tests websites in a real browser, remembers what it found, asks a Z.ai GLM model to interpret the evidence, and publishes the results to GitHub Pages. It runs entirely on GitHub Actions.

**Dashboard:** <https://dikshant-exe.github.io/aura-site-sentinel/> 

![AURA overview, showing the demonstration target](docs/screenshots/overview.png)

## Features

| Area | What is measured |
|---|---|
| Website health | HTTP status and load failures (confirmed by retry), internal broken links, JavaScript errors, failed resources, broken images, blank pages, mobile overflow, viewport tag, TLS validity and expiry |
| Security (passive) | CSP, HSTS, nosniff, framing, referrer policy, cookie attributes and mixed content on every page; redirect chains; connections to private addresses (DNS rebinding) |
| Trust (observations) | Privacy and terms links, trackers and third-party hosts, consent notice, weak image alt text, vague link text. These need a person to confirm and are not legal advice |
| SEO | Title, description, h1, canonical, noindex, Open Graph tags, robots.txt and sitemap.xml |
| Accessibility | All default axe-core rules, plus keyboard reachability, focus visibility and focus traps |
| Performance | Lighthouse performance, accessibility, best practices and SEO; LCP, CLS, TBT, FCP; score regressions against the recent median |
| Visual regression | Desktop and mobile screenshots compared with the previous run; unstable (dynamic) pages are labelled separately |
| AI diagnosis | Likely cause, affected functionality, severity, confidence, repairs and verification steps, each citing recorded evidence |
| Memory | New, persistent, recurring and resolved findings (also closed when a page returns 404/410); run history; activity timeline; third-party dependency changes; schema migrations |
| GitHub | One issue per verified critical finding, no duplicates, comment when it stops reproducing |

The dashboard has a Compare Runs page, an RSS feed (`feed.xml`) of activity for live sites, search and filters across all findings, shareable finding links, CSV and JSON export, light/dark themes and a generator for adding your own site.

AURA never changes or merges code.

## Architecture

```mermaid
flowchart LR
  T[push / daily / manual] --> CI[lint, types, tests, build]
  CI --> S[scan]
  H[(aura-data branch)] --> S
  S --> P[Playwright + axe-core]
  S --> L[Lighthouse]
  S --> V[screenshot diff]
  P & L & V --> M[regression memory]
  M --> AI[Z.ai GLM, evidence only]
  AI --> R[record: issues + history]
  R --> H
  R --> D[GitHub Pages dashboard]
  D --> Q[live smoke test]
```

| Path | Contents |
|---|---|
| `engine/aura/` | Python engine and tests (`engine/tests/`) |
| `dashboard/` | React + Vite + TypeScript dashboard |
| `fixtures/site/` | Demonstration pages with deliberate faults |
| `config/aura.json` | Monitored targets and thresholds |
| `schemas/` | JSON Schemas generated from the data model |

**Stack:** Python 3.13, Pydantic, Playwright, Pillow, axe-core, Lighthouse, TypeScript, React, Vite, GitHub Actions and Pages. No database or server.

## Setup on GitHub

1. **Settings → Pages → Source: GitHub Actions.**
2. Optional, for AI diagnosis: **Settings → Secrets and variables → Actions**, add the secret `ZAI_API_KEY`.
3. **Actions → Monitor and publish → Run workflow.**

On the very first run the dashboard target is skipped, because nothing is deployed yet. From the next run AURA monitors its own live site.

## Monitor your own website

Only test sites you own or have written permission to test. Add to `targets` in `config/aura.json`:

```json
{ "id": "my-site", "name": "My website", "url": "https://example.com/", "authorized": true, "max_pages": 6 }
```

Other options: `exclude_paths`, `mask_selectors` (hide dynamic content from visual comparison), `lighthouse_pages`, `create_issues`. Private and loopback addresses are rejected. Results are published publicly, so do not monitor anything confidential from a public repository.

### Accepted findings

A known limit (for example, GitHub Pages cannot set response headers) can be listed on a target so it stops appearing. Every entry needs a reason and may expire:

```json
"ignore": [{ "rule": "missing-nosniff", "page": "/", "reason": "Host does not allow headers", "until": "2027-06-01" }]
```

Ignored findings are removed from results and counted as "accepted" on the Overview. They show once as resolved in the history.

### Alerts and badge

Add a repository secret `AURA_WEBHOOK_URL` (a Slack or Discord incoming webhook) to get a message when a verified critical problem is new or recurs on a live target. Nothing is sent otherwise.

Status badge: `![AURA](https://img.shields.io/endpoint?url=https://dikshant-exe.github.io/aura-site-sentinel/data/badge.json)`

## GitHub Actions

| Workflow | Triggers | Permissions |
|---|---|---|
| `ci.yml` | pull requests (and called by monitor) | read only, no secrets |
| `monitor.yml` | push to `main`, daily 07:15 `Asia/Kathmandu`, manual | per job: `record` writes history and issues; `deploy` writes Pages |

GitHub may delay scheduled runs, and disables schedules in public repositories after 60 days without activity.

## Z.ai integration

| Setting | Default | Override (repository variable) |
|---|---|---|
| Endpoint | `https://api.z.ai/api/paas/v4` | `ZAI_BASE_URL` |
| Model | `glm-4.7-flash` (listed as free) | `ZAI_MODEL` |
| Backup model | `glm-4.5-flash`, used when the first is overloaded or rejected | `ai.fallback_models` in config |

- Use a **general API** key. The [GLM Coding Plan is limited to officially supported tools](https://docs.z.ai/devpack/usage-policy), so AURA refuses coding endpoints.
- See Z.ai's [API reference](https://docs.z.ai/api-reference/llm/chat-completion) and [pricing](https://docs.z.ai/guides/overview/pricing) (checked December 2026).
- At most 12 calls per run, spaced out, with timeouts, retries and a circuit breaker. Unchanged findings reuse the cached diagnosis.
- Replies must be valid JSON and cite existing evidence IDs, or they are discarded.
- Without a key or when the service fails, tests still run and diagnoses are marked unavailable.

**Status:** the client is covered by tests with a simulated transport. A live run reached Z.ai but the model was overloaded, so a successful live diagnosis is not yet confirmed.

## Local development

```bash
npm ci
pip install -e '.[dev]'
python -m playwright install --with-deps chromium

aura scan --target demo-lab      # writes ./data
npm run build && scripts/assemble_site.sh
python -m http.server -d dist    # http://localhost:8000
```

## Testing

```bash
ruff check engine scripts && mypy && pytest -q
npm run lint && npm run typecheck && npm test && npm run build
```

`pytest` includes integration tests that drive real Chromium and Lighthouse. Skip them with `-m "not browser"`.

## Screenshots

![AURA landing page](docs/screenshots/landing.png)

See also the [launch checklist](docs/LAUNCH_CHECKLIST.md) and [changelog](CHANGELOG.md).

| Accessibility | Mobile |
|---|---|
| ![Accessibility findings](docs/screenshots/accessibility.png) | <img src="docs/screenshots/mobile.png" width="260" alt="Mobile layout"> |

## Security

See [SECURITY.md](SECURITY.md). In short: secrets are only exposed to the scan step on `main`, are never given to Lighthouse or the browser dashboard, and are redacted from logs, reports and history. Page content is treated as untrusted input.

## Limitations

- Automated checks cannot prove a site is accessible, secure or free of bugs.
- Lighthouse results from shared CI runners vary. Live sites use the median of 3 runs.
- Security checks are passive header and markup checks on the start page, not a penetration test.
- Pages behind a login are not tested. Only links in the rendered DOM are followed.
- A finding is resolved when its check runs again on that page, or when the page answers 404/410.
- Trust observations (consent, privacy links) are heuristics and can be wrong; they are marked for manual verification and never open issues.
- Private addresses are blocked for configured URLs, page requests and link redirects, but not for browser-level redirects or Lighthouse. Only configure sites you trust.
- Screenshots accumulate in the `aura-data` branch history.

## Roadmap

- Authenticated page testing: deferred on purpose. Reports and evidence are published on a public site, so testing logged-in pages would publish private content. It needs private storage first.
- Email notifications (webhook alerts exist)

## License

[MIT](LICENSE) © 2026 Dikshant Shrestha. See [CONTRIBUTING.md](CONTRIBUTING.md).
