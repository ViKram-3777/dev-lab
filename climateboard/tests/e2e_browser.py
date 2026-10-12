"""Optional real-browser test (needs:  pip install playwright && playwright install chromium).

Starts the real Flask server with sample upstream data and drives it with headless Chromium.
Run:  python tests/e2e_browser.py [--screenshots docs/screenshots]
"""
import argparse
import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.sync_api import sync_playwright  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402

from scripts.demo_offline import create_demo_app  # noqa: E402

PORT = 5055
BASE = f"http://127.0.0.1:{PORT}"
results, errors = [], []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail else ""))


def main(shots):
    app = create_demo_app()
    app.config["RATE_LIMIT_PER_MINUTE"] = 10_000
    server = make_server("127.0.0.1", PORT, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    def _snap(page, name):
        page.wait_for_timeout(1600)  # let Chart.js finish its entry animation before capturing
        page.screenshot(path=os.path.join(shots, name), full_page=True)
    snap = _snap if shots else (lambda *_: None)
    if shots:
        os.makedirs(shots, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1366, "height": 900}, permissions=["geolocation"],
                                  geolocation={"latitude": 51.5072, "longitude": -0.1276})
        page = ctx.new_page()
        # the 502 is the failure this script injects on purpose; anything else is a real problem
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "status of 502" not in m.text else None)
        page.on("pageerror", lambda e: errors.append(str(e)))

        page.goto(BASE)
        check("welcome screen with 8 popular cities", page.locator("#popular .chip").count() == 8 and page.locator("#welcome").is_visible())

        page.click("#popular .chip:has-text('Pune')")
        page.wait_for_selector(".hero h1")
        check("city chip loads the dashboard", page.inner_text(".hero h1") == "Pune" and not page.locator("#welcome").is_visible())
        check("8 detail tiles, 24 hourly slots, 7 daily rows",
              page.locator(".tile").count() == 8 and page.locator(".hour").count() == 24 and page.locator(".day").count() == 7)
        page.wait_for_timeout(900)
        sizes = page.evaluate("['hourlyChart','aqiChart'].map(id => { const c = document.getElementById(id); return c ? c.getBoundingClientRect().height : 0 })")
        check("both charts rendered", all(h > 100 for h in sizes), str(sizes))
        check("air quality shows AQI value and category", page.inner_text(".aqi-num") == "62" and "Moderate" in page.inner_text(".pill"))
        check("no stray 'null'/'undefined' text rendered", not any(w in page.inner_text("#dashboard") for w in ("null", "undefined", "NaN")))
        check("current temp matches the 'Now' hourly slot", page.inner_text(".temp-big") + "°" == page.locator(".hour strong").first.inner_text())
        check("URL is shareable (lat/lon in query)", "lat=18.52" in page.url and "lon=73.85" in page.url)
        snap(page, "dashboard-light.png")

        # units
        before = page.inner_text(".temp-big")
        page.click("#unitImperial"); page.wait_for_selector(".temp-unit:text-is('°F')")
        check("imperial toggle converts units", page.inner_text(".temp-big") != before and "mph" in page.inner_text(".tiles"))
        page.click("#unitMetric"); page.wait_for_selector(".temp-unit:text-is('°C')")

        # autocomplete with keyboard
        page.fill("#q", "mum")
        page.wait_for_selector("#suggestions li[role=option]")
        check("autocomplete lists matches", "Mumbai" in page.inner_text("#suggestions") and page.get_attribute("#q", "aria-expanded") == "true")
        page.keyboard.press("ArrowDown"); page.keyboard.press("Enter")
        page.wait_for_selector(".hero h1:has-text('Mumbai')")
        check("keyboard selection loads Mumbai", "lat=19.07" in page.url)
        page.fill("#q", "zzzz"); page.wait_for_selector("#suggestions .no-result")
        check("no-results message", "No places found" in page.inner_text("#suggestions"))
        page.keyboard.press("Escape")

        # alerts + sky themes
        page.fill("#q", "delh"); page.wait_for_selector("#suggestions li[role=option]"); page.keyboard.press("Enter")
        page.wait_for_selector(".hero h1:has-text('Delhi')")
        titles = page.locator(".alert strong").all_inner_texts()
        check("heatwave + unhealthy-air alerts for Delhi", "Extreme heat" in titles and "Unhealthy air" in titles, str(titles))
        snap(page, "alerts.png")
        page.fill("#q", "lond"); page.wait_for_selector("#suggestions li[role=option]"); page.keyboard.press("Enter")
        page.wait_for_selector(".hero h1:has-text('London')")
        check("rain sky theme for London", page.get_attribute(".hero", "data-sky") == "rain")
        snap(page, "rain.png")

        # favorites persist across reloads
        page.click("#favBtn")
        page.wait_for_selector("#favorites .chip")
        check("favorite saved as chip", page.locator("#favorites .chip").count() == 1 and page.get_attribute("#favBtn", "aria-pressed") == "true")
        page.goto(BASE)
        page.wait_for_selector(".hero h1")
        check("last location + favorite restored after reload", page.inner_text(".hero h1").startswith("London") and page.locator("#favorites .chip").count() == 1)
        page.click("#favorites .chip-x")
        check("favorite removed", not page.locator("#favorites .chip").count())

        # geolocation
        page.click("#locateBtn")
        page.wait_for_selector(".hero h1:text-is('My location')")
        check("geolocation loads 'My location'", "lat=51.5072" in page.url)

        # dark mode
        page.click("#themeBtn"); page.wait_for_timeout(500)
        check("dark theme applied, charts redrawn", page.evaluate("document.documentElement.dataset.theme") == "dark" and page.locator("#hourlyChart").count() == 1)
        snap(page, "dashboard-dark.png"); page.click("#themeBtn")

        # error handling (inject an upstream failure)
        page.route("**/api/report*", lambda route: route.fulfill(status=502, content_type="application/json", body='{"error":"The weather service is down."}'))
        page.fill("#q", "pun"); page.wait_for_selector("#suggestions li[role=option]"); page.keyboard.press("Enter")
        page.wait_for_selector(".error-box")
        check("error box with retry on API failure", "down" in page.inner_text(".error-box") and page.locator(".error-box button").count() == 1)
        page.unroute("**/api/report*")
        page.click(".error-box button"); page.wait_for_selector(".hero h1")
        check("retry recovers", page.inner_text(".hero h1").startswith("Pune"))

        # geolocation denied
        denied = browser.new_context(viewport={"width": 1366, "height": 900}).new_page()
        denied.goto(BASE); denied.click("#locateBtn"); denied.wait_for_selector(".toast.error", timeout=5000)
        check("denied location shows friendly message", "denied" in denied.inner_text(".toast").lower() or "could not" in denied.inner_text(".toast").lower())

        # mobile
        mobile = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True).new_page()
        mobile.goto(BASE + "?lat=18.5204&lon=73.8567&name=Pune"); mobile.wait_for_selector(".hero h1"); mobile.wait_for_timeout(800)
        check("mobile: no sideways page scroll", not mobile.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1"))
        snap(mobile, "mobile.png")
        browser.close()
    server.shutdown()
    print("\nconsole/page errors:", errors or "none")
    print(f"{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if all(results) and not errors else 1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--screenshots", default=None)
    main(parser.parse_args().screenshots)
