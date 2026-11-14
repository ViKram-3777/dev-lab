"""Optional real-browser test (needs:  pip install playwright && playwright install chromium).

Starts the real server on a temporary instance folder and drives Chromium through the whole product.
Run:  python tests/e2e_browser.py [--screenshots docs/screenshots]
"""
import argparse
import os
import sys
import tempfile
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.sync_api import sync_playwright  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402

from app import create_app  # noqa: E402

PORT = 5059
BASE = f"http://localhost:{PORT}"
results, errors = [], []

ORDERS = ("order_id,order_date,region,units,price,returned\n" + "\n".join(
    f"{i},2025-{i % 12 + 1:02d}-{i % 27 + 1:02d},{['North', 'South', 'East'][i % 3]},{i % 6 + 1},{9.5 + i % 13 * 3:.2f},{'Yes' if i % 9 == 0 else 'No'}" for i in range(1, 121))).encode()


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail else ""))


def painted(page, selector):
    """True if the canvas contains more than a flat background colour (i.e. a chart was really drawn)."""
    return page.evaluate("""(sel) => {
        const c = document.querySelector(sel); if (!c) return false;
        const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; const seen = new Set();
        for (let i = 0; i < d.length; i += 4 * 37) { seen.add(d[i] + ',' + d[i + 1] + ',' + d[i + 2]); if (seen.size > 6) return true; }
        return false; }""", selector)


def field(page, label):
    return page.locator("#tab-explore label.field", has_text=label).locator("select, input").first


def main(shots):
    tmp = tempfile.mkdtemp(prefix="studio-e2e-")
    app = create_app({"SECRET_KEY": "e2e", "UPLOADS_PER_MINUTE": 1000}, instance_path=tmp)
    server = make_server("127.0.0.1", PORT, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    if shots:
        os.makedirs(shots, exist_ok=True)

    def snap(page, name):
        if shots:
            page.wait_for_timeout(1700)
            page.screenshot(path=os.path.join(shots, name), full_page=True)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 1366, "height": 900}, accept_downloads=True)
        page = context.new_page()
        # 4xx responses are requests this script provokes on purpose; anything else is a real problem
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "status of 4" not in m.text else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())

        # ---------------------------------------------------------------- upload flow
        page.goto(BASE)
        check("home shows dropzone, no datasets yet", page.locator("#dropzone").is_visible() and page.locator("#mine").is_hidden())
        snap(page, "home.png")
        page.set_input_files("#fileInput", {"name": "virus.exe", "mimeType": "application/octet-stream", "buffer": b"MZ"})
        page.wait_for_selector("#uploadError:not(:empty)")
        check("wrong file type is rejected with a clear message", "csv" in page.inner_text("#uploadError").lower())
        page.set_input_files("#fileInput", {"name": "orders.csv", "mimeType": "text/csv", "buffer": ORDERS})
        page.wait_for_url("**/d/*")
        page.wait_for_selector("#tab-overview .stat")
        check("real upload opens the workspace with the right row count", "120" in page.inner_text("#tab-overview .stats") and page.inner_text("#dsName") == "orders.csv")
        page.goto(BASE); page.wait_for_selector("#datasets .dataset")
        check("dataset appears in 'Your datasets'", "orders.csv" in page.inner_text("#datasets"))

        # -------------------------------------------------------------- sample + overview
        page.click("#sampleBtn"); page.wait_for_url("**/d/*"); page.wait_for_selector(".suggestion canvas")
        page.wait_for_selector(".suggestion .chart-status:not(:has-text('Loading'))"); page.wait_for_timeout(1500)
        titles = page.locator(".finding strong").all_inner_texts()
        check("findings list the planted data issues", {"Duplicate rows", "Mostly empty column", "Whitespace trimmed"} <= set(titles), str(titles))
        check("suggested charts are painted", page.locator(".suggestion canvas").count() >= 4 and painted(page, ".suggestion canvas"))
        check("quality score shown", page.locator(".ring-inner strong").count() == 1)
        check("no stray 'null'/'undefined' on overview", not any(w in page.inner_text("#tab-overview") for w in ("null", "undefined", "NaN")))
        sample_url = page.url
        snap(page, "overview.png")

        # --------------------------------------------------------------------- columns
        page.click("[data-tab=columns]"); page.wait_for_selector(".col-card")
        total_cards = page.locator(".col-card").count()
        page.fill("#tab-columns input[type=search]", "rev"); page.wait_for_timeout(400)
        check("column search filters cards", page.locator(".col-card").count() == 1 and total_cards >= 10)
        page.fill("#tab-columns input[type=search]", ""); page.wait_for_timeout(400)
        page.select_option("#tab-columns select", "datetime")
        check("column type filter works", page.locator(".col-card").count() == 1)
        page.select_option("#tab-columns select", "")
        snap(page, "columns.png")
        page.fill("#tab-columns input[type=search]", "unit_price"); page.wait_for_timeout(400)
        page.click(".col-card button:has-text('Chart this column')")
        page.wait_for_selector("#tab-explore canvas"); page.wait_for_timeout(1300)
        check("'Chart this column' opens a histogram in Explore", "Distribution of unit_price" in page.inner_text(".chart-title") and painted(page, "#tab-explore canvas"))

        # ----------------------------------------------------------------- correlations
        page.click("[data-tab=correlations]"); page.wait_for_selector(".heatmap")
        check("correlation heatmap with cells", page.locator(".heatmap td.clickable").count() >= 2)
        snap(page, "correlations.png")
        page.locator(".heatmap td.clickable").first.click()
        page.wait_for_selector("#tab-explore canvas"); page.wait_for_timeout(1300)
        check("clicking a cell shows the scatter plot", " vs " in page.inner_text(".chart-title h2") and "correlation r" in page.inner_text(".chart-title"))

        # --------------------------------------------------------------------- explore
        page.click(".segmented button:has-text('Bar')"); page.wait_for_timeout(900)
        field(page, "Aggregation").select_option("mean")
        field(page, "Split by").select_option("customer_segment")
        page.wait_for_timeout(1500)
        check("bar chart: average by category, split by segment", "Mean of" in page.inner_text(".chart-title h2") and "customer_segment" in page.inner_text(".chart-title h2") and painted(page, "#tab-explore canvas"))
        rows_before = page.inner_text(".chart-title p")
        page.click("button:has-text('+ Add filter')")
        page.locator(".filter-row select").first.select_option("region")
        page.locator(".filter-row input").first.fill("north")
        page.wait_for_timeout(1500)
        check("filter reduces the rows used", page.inner_text(".chart-title p") != rows_before and "of 2,425 rows" in page.inner_text(".chart-title p"), page.inner_text(".chart-title p"))
        page.locator(".filter-row .icon-btn").first.click()
        page.click(".segmented button:has-text('Line')"); page.wait_for_timeout(1500)
        check("line chart over time with date grouping control", "over time" in page.inner_text(".chart-title h2") and field(page, "Group dates by").is_visible())
        field(page, "Group dates by").select_option("quarter"); page.wait_for_timeout(1500)
        check("quarterly grouping noted", "quarter" in page.inner_text(".chart-title p"))
        snap(page, "explore-line.png")
        page.click(".segmented button:has-text('Pie')"); page.wait_for_timeout(1400)
        check("pie chart", painted(page, "#tab-explore canvas") and page.locator("label.field", has_text="Aggregation").count() == 1)
        field(page, "Categories").select_option("notes"); page.wait_for_timeout(900)
        page.click(".segmented button:has-text('Histogram')"); page.wait_for_timeout(1400)
        field(page, "Bins").fill("8"); page.wait_for_timeout(1400)
        check("histogram with custom bins", "8 bins" in page.inner_text(".chart-title p"))
        with page.expect_download() as png:
            page.click("button:has-text('Download PNG')")
        check("PNG download works", png.value.suggested_filename.endswith(".png"))
        with page.expect_download() as data:
            page.click("button:has-text('Download data')")
        check("chart data CSV download works", data.value.suggested_filename.endswith(".csv"))
        page.click(".segmented button:has-text('Scatter')"); page.wait_for_timeout(800)
        page.click("button:has-text('+ Add filter')"); page.locator(".filter-row select").first.select_option("units")
        page.locator(".filter-row input").first.fill("999999"); page.wait_for_selector(".chart-message.error", timeout=4000)
        check("impossible filter shows a helpful message, not a broken chart", "No rows match" in page.inner_text(".chart-message"))
        check("no stray 'null'/'undefined' in Explore", not any(w in page.inner_text("#tab-explore") for w in ("null", "undefined", "NaN")))

        # ------------------------------------------------------------------------ data
        page.click("[data-tab=data]"); page.wait_for_selector(".data-table tbody tr")
        check("data table shows first page", page.locator(".data-table tbody tr").count() == 25 and "2,425 rows" in page.inner_text(".pager"))
        page.click(".th-btn:has-text('revenue')"); page.wait_for_timeout(500)
        page.click(".th-btn:has-text('revenue')"); page.wait_for_timeout(600)
        check("sorting by a column (descending)", page.locator("th[aria-sort=descending]").count() == 1)
        page.fill("#tab-data input[type=search]", "standing desk"); page.wait_for_timeout(900)
        check("text search narrows the table", all("Standing Desk" in r for r in page.locator(".data-table tbody tr").all_inner_texts()) and page.locator(".data-table tbody tr").count() > 0)
        page.fill("#tab-data input[type=search]", "")
        page.wait_for_timeout(700)
        page.click("button:has-text('Next ›')"); page.wait_for_timeout(600)
        check("pagination", "page 2 of" in page.inner_text(".pager"))
        snap(page, "data.png")

        # ----------------------------------------------------------------- dark + mobile
        page.click("[data-tab=overview]"); page.wait_for_timeout(600)
        page.click("#themeBtn"); page.wait_for_timeout(500)
        check("dark theme redraws charts", page.evaluate("document.documentElement.dataset.theme") == "dark" and painted(page, ".suggestion canvas"))
        snap(page, "overview-dark.png"); page.click("#themeBtn")

        phone = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        mobile = phone.new_page(); mobile.goto(sample_url.replace("localhost", "localhost"))
        check("a different browser can't open someone else's dataset", "not found" in mobile.inner_text("main").lower())
        mobile.goto(BASE); mobile.click("#sampleBtn"); mobile.wait_for_selector(".suggestion canvas"); mobile.wait_for_timeout(1000)
        flat = lambda: mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")  # noqa: E731
        ok_overview = flat()
        mobile.click("[data-tab=explore]"); mobile.wait_for_timeout(1200)
        ok_explore = flat()
        mobile.click("[data-tab=correlations]"); mobile.wait_for_timeout(500)
        check("mobile: no sideways page scroll (overview, explore, correlations)", ok_overview and ok_explore and flat())
        mobile.click("[data-tab=overview]"); snap(mobile, "mobile.png")

        # --------------------------------------------------------------------- delete
        page.goto(sample_url); page.wait_for_selector("#deleteBtn"); page.click("#deleteBtn"); page.wait_for_url(BASE + "/")
        page.wait_for_selector("#datasets .dataset")
        check("deleting returns home and the dataset is gone", page.locator("#datasets .dataset").count() == 1 and page.goto(sample_url).status == 404)
        browser.close()
    server.shutdown()
    print("\nconsole/page errors:", errors or "none")
    print(f"{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if all(results) and not errors else 1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--screenshots", default=None)
    main(parser.parse_args().screenshots)
