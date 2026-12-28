"""Optional real browser geometry check with Playwright Chromium.

Starts the target workspace on a throwaway SQLite database, seeds the
deterministic fixtures, then measures scrollWidth against clientWidth,
visible touch target sizes and drawer behaviour at the three task
viewports. Requires playwright plus a Chromium build; the main verifier
in run_verifier.sh does not depend on a browser.

Usage: python3 verifier/playwright_geometry.py [workspace-dir]
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "workspace"
PORT = 18741
VIEWPORTS = [(1440, 900), (768, 1024), (390, 844)]


def wait_ready(deadline=30):
    start = time.time()
    while time.time() - start < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/v1/bridges/", timeout=2) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.3)
    return False


def main():
    from playwright.sync_api import sync_playwright

    tmp = tempfile.mkdtemp(prefix="bridge-geometry-")
    env = dict(os.environ)
    env["BRIDGE_SQLITE_PATH"] = str(Path(tmp) / "geometry.sqlite3")
    env["DJANGO_DEBUG"] = "1"
    env.pop("POSTGRES_HOST", None)
    python = sys.executable
    subprocess.run([python, "manage.py", "migrate", "--noinput"], cwd=TARGET, env=env,
                   check=True, capture_output=True, text=True)
    subprocess.run([python, "seed_bridges.py"], cwd=TARGET, env=env,
                   check=True, capture_output=True, text=True)
    server = subprocess.Popen(
        [python, "manage.py", "runserver", f"127.0.0.1:{PORT}", "--noreload"],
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
                page.goto(f"http://127.0.0.1:{PORT}/", wait_until="networkidle")
                metrics = page.evaluate(
                    """() => {
                      const root = document.documentElement;
                      const targets = Array.from(document.querySelectorAll('.btn, .drawer-toggle, .menu-button, input, select'))
                        .filter(el => el.offsetParent !== null || el.getClientRects().length)
                        .map(el => { const r = el.getBoundingClientRect(); return {w: r.width, h: r.height}; })
                        .filter(r => r.w > 0 && r.h > 0);
                      const toggle = document.querySelector('[aria-expanded]');
                      return {
                        scrollWidth: root.scrollWidth,
                        clientWidth: root.clientWidth,
                        minTargetH: targets.length ? Math.min(...targets.map(t => t.h)) : null,
                        minTargetW: targets.length ? Math.min(...targets.map(t => t.w)) : null,
                        drawerToggleVisible: toggle ? toggle.getClientRects().length > 0 && getComputedStyle(toggle).display !== 'none' : false,
                        ariaExpanded: toggle ? toggle.getAttribute('aria-expanded') : null
                      };
                    }"""
                )
                metrics["viewport"] = f"{width}x{height}"
                print(json.dumps(metrics))
                if metrics["scrollWidth"] > metrics["clientWidth"]:
                    failures.append(f"{width}x{height} horizontal overflow")
                if metrics["minTargetH"] is not None and metrics["minTargetH"] < 44:
                    failures.append(f"{width}x{height} touch target height {metrics['minTargetH']}")
                if width < 1024 and not metrics["drawerToggleVisible"]:
                    failures.append(f"{width}x{height} drawer toggle not visible")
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
