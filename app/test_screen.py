"""Runs app/web/screen_test.js in a real browser, on a throwaway copy, so your jobs and materials aren't touched.

Needs Playwright (pip install playwright; playwright install chromium). Without it, this is skipped.
BROWSER=msedge or chrome uses a browser that's already installed.
"""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


@unittest.skipUnless(sync_playwright, "Playwright isn't installed")
class Screen(unittest.TestCase):
    def test_the_screen(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            for d in ("app", "tools", "parts", "examples", "captures"):
                shutil.copytree(ROOT / d, Path(t) / d, ignore=shutil.ignore_patterns("__pycache__", "*.log"))
            (Path(t) / "jobs/sheets").mkdir(parents=True)
            shutil.copy(ROOT / "app/test_data/bed.json", Path(t) / "jobs/sheets/first.json")        # a used sheet, with old cuts on it
            with socket.create_server(("127.0.0.1", 0)) as s:
                port = s.getsockname()[1]
            srv = subprocess.Popen([sys.executable, "-B", "app/server.py", "--no-browser", "--port", str(port)], cwd=t, stdout=subprocess.DEVNULL)
            try:
                for _ in range(100):
                    try:
                        socket.create_connection(("127.0.0.1", port), 1).close()
                        break
                    except OSError:
                        time.sleep(0.1)
                with sync_playwright() as p:
                    b = p.chromium.launch(channel=os.environ.get("BROWSER"))
                    page = b.new_page(bypass_csp=True, viewport={"width": 1500, "height": 950})
                    wrong = []
                    page.on("pageerror", lambda e: wrong.append(str(e)))
                    page.goto(f"http://127.0.0.1:{port}/")
                    page.wait_for_function("typeof S!=='undefined'&&S&&fontList.length>1", timeout=60000)
                    page.set_default_timeout(0)
                    got = page.evaluate("async only=>{await import('/screen_test.js'); return screenTest(only)}", os.environ.get("ONLY", ""))
                    if os.environ.get("SHOT"):
                        page.screenshot(path=os.environ["SHOT"])
                    b.close()
            finally:
                srv.terminate()
                srv.wait()
        print(f"\n{sum(r[0] == 'pass' for r in got)} of {len(got)} screen checks passed")
        self.assertEqual([r for r in got if r[0] != "pass"], [])
        self.assertEqual(wrong, [])
        self.assertTrue(got)


if __name__ == "__main__":
    unittest.main()
