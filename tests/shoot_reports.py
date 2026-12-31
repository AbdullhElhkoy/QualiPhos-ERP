"""Screenshots of the five report screens at 390 and 1366, with the fixture data."""

import sys

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8811"
PAGES = [
    ("production-bags", "/reports/production-bags/"),
    ("sacks-delivery-prep", "/reports/sacks-delivery-prep/"),
    ("quantities", "/reports/quantities/"),
    ("day-analysis", "/reports/day-analysis/"),
    ("loadings-bags-export", "/reports/loadings/bags-export/"),
]
WIDTHS = (1366, 390)


def main():
    with sync_playwright() as play:
        browser = play.chromium.launch()
        for width in WIDTHS:
            page = browser.new_page(viewport={"width": width, "height": 900})
            page.goto(f"{BASE}/login/", wait_until="load")
            page.fill('input[name="username"]', "admin")
            page.fill('input[name="password"]', "Passw0rd!2026")
            page.click('button[type="submit"], input[type="submit"]')
            page.wait_for_load_state("load")
            for name, path in PAGES:
                page.goto(BASE + path, wait_until="load")
                page.wait_for_timeout(400)
                out = f"/downloads/report-{name}-{width}.png"
                page.screenshot(path=out, full_page=True)
                print(out, page.title())
            page.close()
        browser.close()


if __name__ == "__main__":
    sys.exit(main())
