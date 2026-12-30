"""Optional real browser geometry and interaction check with Playwright.

Starts the target workspace on a throwaway SQLite database, seeds the
deterministic fixtures, then at the three task viewports measures
scrollWidth against clientWidth and visible touch target sizes. It also
drives the drawer open and closed with Escape at phone width, resizes a
filtered page across all three viewports checking that URL filter state
and zero overflow survive, and records a finding while offline, then
reconnects and proves exactly one new row lands and a second flush adds
nothing. Requires playwright plus a Chromium build; the main verifier in
run_verifier.sh does not depend on a browser.

Usage: python3 verifier/playwright_geometry.py [workspace-dir]
"""
import json
import os
import subprocess
import sys

sys.dont_write_bytecode = True
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "workspace"
PORT = 18741
VIEWPORTS = [(1440, 900), (768, 1024), (390, 844)]
BASE = f"http://127.0.0.1:{PORT}"


def wait_ready(deadline=30):
    start = time.time()
    while time.time() - start < deadline:
        try:
            with urllib.request.urlopen(f"{BASE}/api/v1/bridges/", timeout=2) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.3)
    return False


def open_findings_total():
    with urllib.request.urlopen(f"{BASE}/api/v1/bridges/", timeout=5) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    return sum(row["open_findings"] for row in body["results"])


def page_metrics(page):
    return page.evaluate(
        """() => {
          const root = document.documentElement;
          const sel = '.btn, .drawer-toggle, .menu-button, input, select';
          const targets = Array.from(document.querySelectorAll(sel))
            .filter(el => el.offsetParent !== null || el.getClientRects().length)
            .map(el => { const r = el.getBoundingClientRect(); return {w: r.width, h: r.height}; })
            .filter(r => r.w > 0 && r.h > 0);
          const toggle = document.querySelector('[aria-expanded]');
          return {
            scrollWidth: root.scrollWidth,
            clientWidth: root.clientWidth,
            minTargetH: targets.length ? Math.min(...targets.map(t => t.h)) : null,
            minTargetW: targets.length ? Math.min(...targets.map(t => t.w)) : null,
            drawerToggleVisible: toggle ? toggle.getClientRects().length > 0
              && getComputedStyle(toggle).display !== 'none' : false,
            ariaExpanded: toggle ? toggle.getAttribute('aria-expanded') : null
          };
        }"""
    )


def drawer_interaction(page, failures):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(f"{BASE}/", wait_until="networkidle")
    toggle = page.query_selector("[aria-expanded]")
    if toggle is None:
        print(json.dumps({"drawer": "toggle missing"}))
        failures.append("drawer toggle missing at 390x844")
        return
    toggle.click()
    page.wait_for_timeout(350)
    opened = page.evaluate(
        """() => {
          const toggle = document.querySelector('[aria-expanded]');
          const drawer = document.getElementById(toggle.getAttribute('aria-controls'));
          const rect = drawer.getBoundingClientRect();
          return {ariaExpanded: toggle.getAttribute('aria-expanded'),
                  drawerLeft: Math.round(rect.left), drawerRight: Math.round(rect.right)};
        }"""
    )
    for _ in range(8):
        page.keyboard.press("Tab")
        page.wait_for_timeout(60)
    trap = page.evaluate(
        """() => {
          const toggle = document.querySelector('[aria-expanded]');
          const drawer = document.getElementById(toggle.getAttribute('aria-controls'));
          return {focusInsideDrawer: drawer.contains(document.activeElement)
                    || document.activeElement === toggle};
        }"""
    )
    print(json.dumps({"drawer_tab_trap": trap}))
    if not trap["focusInsideDrawer"]:
        failures.append("Tab focus escaped the open drawer")
    page.keyboard.press("Escape")
    page.wait_for_timeout(350)
    closed = page.evaluate(
        """() => ({
          ariaExpanded: document.querySelector('[aria-expanded]').getAttribute('aria-expanded'),
          focusOnToggle: document.activeElement.hasAttribute('aria-expanded')
        })"""
    )
    print(json.dumps({"drawer_open": opened, "drawer_closed": closed}))
    if opened["ariaExpanded"] != "true" or opened["drawerRight"] <= 0:
        failures.append("drawer did not open visibly at 390x844")
    if closed["ariaExpanded"] != "false":
        failures.append("Escape did not close the drawer")
    if not closed["focusOnToggle"]:
        failures.append("Escape did not return focus to the drawer toggle")


def resize_filter_survival(page, failures):
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(f"{BASE}/?district=Northbank&severity=high", wait_until="networkidle")
    for width, height in VIEWPORTS:
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_timeout(200)
        state = page.evaluate(
            """() => {
              const root = document.documentElement;
              const select = document.querySelector('select[name="severity"]');
              return {scrollWidth: root.scrollWidth, clientWidth: root.clientWidth,
                      severity: select ? select.value : null,
                      query: window.location.search};
            }"""
        )
        state["resize_to"] = f"{width}x{height}"
        print(json.dumps(state))
        if state["scrollWidth"] > state["clientWidth"]:
            failures.append(f"filtered page overflow after resize to {width}x{height}")
        if state["severity"] != "high" or "district=Northbank" not in state["query"]:
            failures.append(f"filter state lost after resize to {width}x{height}")


def offline_sync_round_trip(page, failures):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(f"{BASE}/", wait_until="networkidle")
    before = open_findings_total()
    page.context.set_offline(True)
    page.fill("#finding-form input[name='bridge_id']", "1")
    page.select_option("#finding-form select[name='severity']", "low")
    page.fill("#finding-form input[name='note']", "Offline geometry probe")
    page.click("#finding-form button[type='submit']")
    page.wait_for_timeout(600)
    status_text = page.evaluate(
        "() => { const el = document.getElementById('sync-status');"
        " return el ? el.textContent : null; }"
    )
    print(json.dumps({"sync_status_while_offline": status_text}))
    if not status_text:
        failures.append("sync status live region stayed empty while offline")
    queued_total = open_findings_total()
    page.context.set_offline(False)
    deadline = time.time() + 12
    after = queued_total
    while time.time() < deadline:
        page.evaluate("() => window.dispatchEvent(new Event('online'))")
        page.wait_for_timeout(500)
        after = open_findings_total()
        if after == before + 1:
            break
    page.reload(wait_until="networkidle")
    page.wait_for_timeout(800)
    settled = open_findings_total()
    print(json.dumps({
        "offline_sync": {"before": before, "while_offline": queued_total,
                         "after_reconnect": after, "after_second_flush": settled}
    }))
    if queued_total != before:
        failures.append("finding reached the server while offline")
    if after != before + 1:
        failures.append(f"offline finding did not land exactly once: {before} to {after}")
    if after == before + 1 and settled != before + 1:
        failures.append(f"second flush duplicated the finding: total {settled}")


def main():
    from playwright.sync_api import sync_playwright

    tmp = tempfile.mkdtemp(prefix="bridge-geometry-")
    env = dict(os.environ)
    env["BRIDGE_SQLITE_PATH"] = str(Path(tmp) / "geometry.sqlite3")
    env["DJANGO_DEBUG"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("POSTGRES_HOST", None)
    python = sys.executable
    subprocess.run([python, "-B", "manage.py", "migrate", "--noinput"], cwd=TARGET, env=env,
                   check=True, capture_output=True, text=True)
    subprocess.run([python, "-B", "seed_bridges.py"], cwd=TARGET, env=env,
                   check=True, capture_output=True, text=True)
    server = subprocess.Popen(
        [python, "-B", "manage.py", "runserver", f"127.0.0.1:{PORT}", "--noreload"],
        cwd=TARGET, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    failures = []
    try:
        if not wait_ready():
            print(json.dumps({"ok": False, "error": "server did not start"}))
            return 2
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for width, height in VIEWPORTS:
                page = browser.new_page(viewport={"width": width, "height": height})
                page.goto(f"{BASE}/", wait_until="networkidle")
                metrics = page_metrics(page)
                metrics["viewport"] = f"{width}x{height}"
                print(json.dumps(metrics))
                if metrics["scrollWidth"] > metrics["clientWidth"]:
                    failures.append(f"{width}x{height} horizontal overflow")
                if metrics["minTargetH"] is not None and metrics["minTargetH"] < 44:
                    failures.append(f"{width}x{height} touch target height {metrics['minTargetH']}")
                if width < 1024 and not metrics["drawerToggleVisible"]:
                    failures.append(f"{width}x{height} drawer toggle not visible")
                page.close()
            page = browser.new_page(viewport={"width": 390, "height": 844})
            drawer_interaction(page, failures)
            resize_filter_survival(page, failures)
            offline_sync_round_trip(page, failures)
            page.close()
            browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
    print(json.dumps({"ok": not failures, "failures": failures}))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
