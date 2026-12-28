"""The check runner stops a check that runs past its limit, and the Chrome that check launched.

Playwright starts Chrome in a process group of its own, so killing the check's group leaves Chrome
running. Leftover headless Chromes then take the pages that `open -a "Google Chrome"` sends.
"""
import os
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CHROME = os.environ.get("SECOND_LOOK_CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
PLAYWRIGHT = os.path.join(ROOT, "node_modules", "playwright", "index.mjs")


def running(marker):
    found = subprocess.run(["pgrep", "-f", "--", marker], capture_output=True, text=True).stdout.split()
    return [int(p) for p in found]


@unittest.skipUnless(os.path.exists(CHROME) and os.path.exists(PLAYWRIGHT), "needs Chrome and Playwright")
class TimeoutStopsChrome(unittest.TestCase):
    def test_a_timed_out_check_leaves_no_chrome(self):
        marker = "--second-look-runner-test=" + uuid.uuid4().hex
        with tempfile.TemporaryDirectory() as checks:
            with open(os.path.join(checks, "report-hangs.mjs"), "w") as f:
                f.write(textwrap.dedent(f"""
                    import {{chromium}} from {PLAYWRIGHT!r};
                    const browser = await chromium.launch({{executablePath: {CHROME!r}, headless: true, args: [{marker!r}]}});
                    // an idle Chrome quits when the check dies; one with pages open keeps running
                    for (let i = 0; i < 4; i++) await (await browser.newPage()).setContent('<p>open</p>');
                    console.log('launched');
                    await new Promise(() => {{}});
                """))
            env = dict(os.environ, SECOND_LOOK_CHECKS_DIR=checks)
            try:
                run = subprocess.run(["node", os.path.join(HERE, "run-report-checks.mjs"), "6"],
                                     capture_output=True, text=True, env=env, timeout=60)
                self.assertIn("TIMEOUT after 6s", run.stdout)
                self.assertIn("launched", run.stdout, "the check never started Chrome, so this proves nothing")
                self.assertEqual(run.returncode, 1)
                deadline = time.time() + 5
                while running(marker) and time.time() < deadline:
                    time.sleep(0.2)
                self.assertEqual(running(marker), [], "Chrome outlived the check that launched it")
            finally:
                for pid in running(marker):
                    try:
                        os.kill(pid, 9)
                    except OSError:
                        pass


if __name__ == "__main__":
    unittest.main()
