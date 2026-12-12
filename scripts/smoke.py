"""Open a deployed dashboard in a real browser and check every section renders without errors."""

import sys
import time

from playwright.sync_api import sync_playwright

SECTIONS = {
    "": "Find what broke on your website, with the evidence",
    "overview": "Overview",
    "guide": "How to use",
    "findings": "All Findings",
    "health": "Website Health",
    "accessibility": "Accessibility Intelligence",
    "performance": "Performance Analytics",
    "visual": "Visual Regression",
    "diagnostics": "AI Diagnostics",
    "reports": "Historical Reports",
    "activity": "Activity Timeline",
    "compare": "Compare Runs",
    "architecture": "Architecture and Documentation",
}


def main(url: str) -> int:
    url = url.rstrip("/") + "/"
    problems: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        for attempt in range(6):  # a new deployment can take a moment to propagate
            response = page.goto(url + "data/latest.json")
            if response and response.ok:
                break
            time.sleep(10 * (attempt + 1))
        else:
            problems.append("data/latest.json is not served")
        page.on("pageerror", lambda e: problems.append(f"exception: {e}"))
        page.on("console", lambda m: problems.append(f"console: {m.text}") if m.type == "error" else None)
        page.goto(url, wait_until="networkidle")
        for key, title in SECTIONS.items():
            page.evaluate("h => { location.hash = h }", f"/{key}")
            page.get_by_role("heading", level=1, name=title).wait_for(timeout=10_000)
            if page.get_by_role("alert").count():
                problems.append(f"{key}: data error")
        browser.close()
    for problem in problems:
        print(problem)
    print("smoke test failed" if problems else f"{len(SECTIONS)} sections render at {url}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
