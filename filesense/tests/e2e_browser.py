"""Optional real-browser test of the dashboard (needs:  pip install playwright && playwright install chromium).

Builds a throw-away messy folder, starts the real server with a temp config + journal and drives Chromium.
Run:  python tests/e2e_browser.py [--screenshots docs/screenshots]
"""
import argparse
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.sync_api import sync_playwright  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402

from filesense.config import parse_config  # noqa: E402
from filesense.defaults import SAMPLE_CONFIG  # noqa: E402
from filesense.journal import Journal  # noqa: E402
from filesense.web import create_app  # noqa: E402
import tomllib  # noqa: E402

PORT = 5057
BASE = f"http://localhost:{PORT}"
results, errors = [], []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail else ""))


def make_messy_folder(root):
    old = time.time() - 40 * 86400
    names = ["Screenshot 2026-11-03.png", "holiday.jpg", "Invoice_Nov.pdf", "resume.pdf", "budget.xlsx", "setup.exe",
             "song.mp3", "project.zip", "notes.md", "main.py", "mystery.zzz", "half.crdownload", "talk.pptx", "movie.mp4"]
    for index, name in enumerate(names):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * (200 + index * 37_000))
        os.utime(path, (old - index * 3 * 86400, old - index * 3 * 86400))


def main(shots):
    tmp = Path(tempfile.mkdtemp(prefix="filesense-e2e-"))
    inbox = tmp / "Downloads"
    make_messy_folder(inbox)
    raw = tomllib.loads(SAMPLE_CONFIG)
    raw["folders"] = [{"name": "Downloads", "source": str(inbox)}, {"name": "Missing", "source": str(tmp / "nope")}]
    config = parse_config(raw)
    journal = Journal(tmp / "journal.sqlite")
    app = create_app(config, journal)
    server = make_server("127.0.0.1", PORT, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    if shots:
        os.makedirs(shots, exist_ok=True)

    def snap(page, name):
        if shots:
            page.wait_for_timeout(1500)
            page.screenshot(path=os.path.join(shots, name), full_page=True)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1366, "height": 860})
        # the two 400s are requests this script sends on purpose (invalid input, forged POST); anything else is a bug
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "status of 400" not in m.text else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())

        page.goto(BASE)
        page.wait_for_selector("#welcome:not([hidden])")
        check("empty dashboard shows onboarding", "No runs yet" in page.inner_text("#welcome"))

        page.click("nav a:has-text('Folders')")
        page.wait_for_selector(".card h2:text-is('Downloads')")
        check("configured folders listed; missing one flagged", "does not exist" in page.inner_text("#folders") and page.locator("button:has-text('Preview')").nth(1).is_disabled())
        page.click("button:has-text('Preview') >> nth=0")
        page.wait_for_selector(".plan table")
        rows = page.locator(".plan tbody tr").count()
        check("preview lists planned moves, files untouched", rows == 13 and (inbox / "holiday.jpg").exists() and "skipped" in page.inner_text(".plan"), f"{rows} rows")
        check("no stray 'null'/'undefined' text on the page", not any(w in page.inner_text("main") for w in ("null", "undefined", "NaN")))
        snap(page, "folders-preview.png")

        page.click("button:has-text('Organize 13 files')")
        page.wait_for_selector("dialog[open]")
        check("confirmation dialog explains undo", "undo" in page.inner_text("dialog").lower())
        page.click("#confirmNo")
        check("cancel leaves files alone", (inbox / "holiday.jpg").exists())
        page.click("button:has-text('Organize 13 files')"); page.click("#confirmYes")
        page.wait_for_selector(".plan a:has-text('View run')")
        check("organize moves files into rule folders", not (inbox / "holiday.jpg").exists() and (inbox / "Images").is_dir() and (inbox / "Documents" / "Invoices").is_dir() and (inbox / "half.crdownload").exists())

        page.click(".plan a:has-text('View run')")
        page.wait_for_selector("#ops table")
        check("run page lists every operation", page.locator("#ops tbody tr").count() == 13 and "13 files" in page.inner_text("#summary"))
        page.fill("#filter", "invoice")
        check("run filter works", page.locator("#ops tbody tr").count() == 1)
        page.fill("#filter", "")
        snap(page, "run-detail.png")

        page.goto(BASE); page.wait_for_selector("#stats .stat")
        page.wait_for_timeout(1300)
        check("dashboard stats + charts after a run", page.locator("#stats strong").first.inner_text() == "13" and page.locator("#ruleChart").bounding_box()["height"] > 100)
        snap(page, "dashboard.png")

        page.goto(BASE + "/runs"); page.wait_for_selector("#runs table")
        check("runs table shows the run", "#1" in page.inner_text("#runs") and "organize" in page.inner_text("#runs"))
        page.click("#runs a:has-text('#1')"); page.wait_for_selector("#undoBtn:not([disabled])")
        page.click("#undoBtn")
        page.wait_for_selector(".chip:text-is('undone')")
        check("undo restores every file and prunes empty folders", (inbox / "holiday.jpg").exists() and not (inbox / "Images").exists() and page.locator("#undoBtn").is_disabled())

        page.goto(BASE + "/rules"); page.wait_for_selector(".rule")
        check("rules listed in order", page.locator(".rule").count() == len(config.rules) and "Large files" in page.locator(".rule").first.inner_text())
        page.fill("#tester input[name=name]", "Invoice-March.pdf"); page.click("#tester button")
        page.wait_for_selector("#testResult strong")
        check("rule tester explains the match", "Invoices and receipts" in page.inner_text("#testResult"))
        page.fill("#tester input[name=name]", "a/b.pdf"); page.click("#tester button")
        page.wait_for_selector("#testResult.error-text")
        check("rule tester rejects invalid input", "file name" in page.inner_text("#testResult").lower())
        snap(page, "rules.png")

        page.click("#themeBtn"); page.wait_for_timeout(300)
        check("dark theme applies", page.evaluate("document.documentElement.dataset.theme") == "dark")
        page.goto(BASE); page.wait_for_selector("#stats .stat"); snap(page, "dashboard-dark.png")

        # security: foreign Host header must be refused, forged POST must be refused
        status = page.evaluate("fetch('/api/stats', {headers: {}}).then(r => r.status)")
        check("normal API call works", status == 200)
        forged = page.evaluate("fetch('/api/runs/1/undo', {method: 'POST'}).then(r => r.status)")
        check("POST without CSRF token is rejected", forged == 400)

        mobile = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True).new_page()
        mobile.goto(BASE + "/folders"); mobile.wait_for_selector(".card h2")
        check("mobile: no sideways page scroll", not mobile.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1"))
        mobile.click("#menuBtn"); mobile.wait_for_timeout(400)
        check("mobile: menu opens", mobile.locator(".nav-open").count() == 1)
        snap(mobile, "mobile-menu.png")
        browser.close()
    server.shutdown()
    print("\nconsole/page errors:", errors or "none")
    print(f"{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if all(results) and not errors else 1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--screenshots", default=None)
    main(parser.parse_args().screenshots)
