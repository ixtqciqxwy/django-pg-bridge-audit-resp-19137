"""Browser end to end test entry point.

Wraps verifier/playwright_geometry.py, which drives Chromium at
1440x900, 768x1024 and 390x844: zero horizontal overflow, touch target
sizes, drawer open with Tab containment, Escape close with focus
return, filter state across resizes, and an offline finding that lands
exactly once after reconnect. Skips with an explicit reason when
Playwright or its Chromium build is unavailable.

Usage: python3 verifier/test_e2e_playwright.py [workspace-dir]
"""
import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "workspace")


class PlaywrightEndToEndTests(unittest.TestCase):
    @unittest.skipUnless(
        importlib.util.find_spec("playwright") is not None,
        "playwright not installed in this interpreter",
    )
    def test_geometry_drawer_resize_and_offline_sync(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "verifier/playwright_geometry.py"), TARGET],
            capture_output=True,
            text=True,
            check=False,
            timeout=180,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout[-2000:] + proc.stderr[-500:])


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2)
