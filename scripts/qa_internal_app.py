"""Small browser smoke check for the local internal-app profile.

The script intentionally exercises only the operator login and read-only
status/library views. It never scans or mutates the authorized music root.
"""

from __future__ import annotations

import os
from pathlib import Path

from playwright.sync_api import sync_playwright


def main() -> int:
    token = os.environ.get("AUDIO_PLATFORM_QA_TOKEN", "x" * 32)
    screenshot = Path("runtime/qa-console.png")
    screenshot.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 960})
        page.goto("http://127.0.0.1:5173/", wait_until="networkidle")
        page.get_by_label("Operator token").fill(token)
        page.get_by_role("button", name="Enter studio").click()
        page.wait_for_selector("text=Studio pulse")
        page.wait_for_timeout(500)
        page.screenshot(path=str(screenshot), full_page=True)
        assert page.locator("a.nav-link").filter(has_text="Library").is_visible()
        assert page.get_by_text("DEPENDENCIES").is_visible()
        for label, heading in (
            ("Operations", "Transform operations"),
            ("Activity", "Activity timeline"),
            ("Evaluation", "Evaluation runs"),
            ("Evidence", "Evidence ledger"),
            ("Benchmarks", "Benchmark profiles"),
        ):
            page.locator("a.nav-link").filter(has_text=label).click()
            page.get_by_role("heading", name=heading).wait_for()
        browser.close()
    print(f"browser smoke passed; screenshot={screenshot}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
