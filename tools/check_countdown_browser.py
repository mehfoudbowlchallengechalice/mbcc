"""Check the temporary countdown's ticking, deadline, timezone and narrow layout.

Run with the optional Playwright tooling used by check_streamlit_browser.py.
No backend or external network requests are needed.
"""
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    root = Path(__file__).resolve().parents[1]
    markup = (root / "web_app/countdown.html").read_text()
    output = root / "outputs/countdown"
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            for zone in ("America/New_York", "America/Los_Angeles", "Asia/Tokyo"):
                page = browser.new_page(viewport={"width": 710, "height": 158}, timezone_id=zone)
                requests = []
                page.on("request", lambda request: requests.append(request.url))
                page.clock.install(time=datetime.fromisoformat("2026-12-09T15:58:57+00:00"))
                page.set_content(markup)
                assert page.locator(".number").all_text_contents() == ["01", "01", "01", "03"]
                page.clock.run_for(1000)
                assert page.locator(".number").all_text_contents() == ["01", "01", "01", "02"]
                # Resume from a suspended/background tab: recompute from the
                # deadline rather than subtracting only one second per callback.
                page.clock.fast_forward(90000)
                assert page.locator(".number").all_text_contents() == ["01", "00", "59", "32"]
                assert not requests
                page.close()

            page = browser.new_page(viewport={"width": 710, "height": 158})
            page.clock.install(time=datetime.fromisoformat("2026-12-10T16:59:58+00:00"))
            page.set_content(markup)
            page.clock.run_for(1000)
            assert page.locator("#seconds").inner_text() == "01"
            page.clock.run_for(1000)
            assert page.locator(".number").all_text_contents() == ["00"] * 4
            assert page.get_by_role("status").inner_text() == "Deadline reached"
            page.clock.fast_forward(86400000)
            assert page.locator(".number").all_text_contents() == ["00"] * 4
            assert page.locator(".countdown").is_visible()
            page.close()

            # Reloading after the deadline must also stay at zero.
            page = browser.new_page(viewport={"width": 320, "height": 158})
            page.clock.install(time=datetime.fromisoformat("2026-12-11T17:00:00+00:00"))
            page.set_content(markup)
            assert page.locator(".number").all_text_contents() == ["00"] * 4
            assert page.get_by_role("status").is_visible()
            assert page.evaluate("document.documentElement.scrollHeight <= innerHeight")
            page.screenshot(path=str(output / "deadline-reached.png"))
            page.close()

            for name, width in (("small-phone", 275), ("phone", 345), ("desktop", 710)):
                page = browser.new_page(viewport={"width": width, "height": 158})
                page.clock.install(time=datetime.fromisoformat("2026-12-06T17:00:00+00:00"))
                page.set_content(markup)
                assert page.locator(".number").all_text_contents() == ["04", "00", "00", "00"]
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                assert page.evaluate("document.documentElement.scrollHeight <= innerHeight")
                page.screenshot(path=str(output / f"countdown-{name}.png"))
                page.close()
        finally:
            browser.close()
    print("Countdown checks passed: ticking, Eastern deadline, background recovery, zero state, and mobile layout.")


if __name__ == "__main__":
    main()
