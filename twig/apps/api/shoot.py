"""Screenshot one page. Run as its own process so Playwright gets a normal event loop:

    python shoot.py <url> <out.png> <width> <height>

Uses the Microsoft Edge (or Chrome) already installed, so no browser download is needed.
"""

import sys

from playwright.sync_api import sync_playwright


def main() -> None:
    url, out, width, height = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    with sync_playwright() as p:
        browser = None
        for channel in ("msedge", "chrome", None):
            try:
                browser = p.chromium.launch(channel=channel) if channel else p.chromium.launch()
                break
            except Exception:
                continue
        if browser is None:
            sys.exit("no browser: install Microsoft Edge or Chrome")
        page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
        page.goto(url, wait_until="networkidle", timeout=90_000)
        page.wait_for_timeout(500)  # let fonts and the first animation settle
        page.screenshot(path=out, full_page=True)
        browser.close()


if __name__ == "__main__":
    main()
