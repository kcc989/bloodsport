"""Verify a take without a window, from the checkout and from an installed recorder. Requires Chromium."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
CLI = HERE.parent
# Hold Up, then mark one frame. The console gets this take in place of the one from a window.
TAKE = """import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import console
events = [dict(tick=t, action=a, held=h) for t, a, h in
          ((2, "clear", True), (9, "clear", False), (12, "mark", True), (13, "mark", False))]
console.interact = lambda *args: (console.MAP.record(events), None)
console.run(Path("app"), Path(sys.argv[2]), "native", None)
"""


class Console(unittest.TestCase):
    def test_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            def run(*args):
                return subprocess.run(list(map(str, args)), cwd=tmp, check=True, timeout=300,
                                      stdout=subprocess.PIPE, text=True).stdout

            run(sys.executable, CLI.parents[1]/"scripts/sdk.py", "sdk.tar.gz", "--with-hosts", "--with-extras")
            run(CLI/"bloodsport", "new", "app", "--template", "rail", "--kit", "sdk.tar.gz")
            run(sys.executable, CLI/"recording/install.py", "sdk.tar.gz", "input", "--example", "rail")
            installed = Path(tmp)/"input/tools/cli"
            for name, folder in (("checkout", HERE), ("installed", installed/"rail")):
                run(sys.executable, "-c", TAKE, folder, name)
                result = json.loads(run(sys.executable, folder/"console.py", "app", name+"-again", "--replay", name))
                self.assertTrue(result["verified_replay"])
                self.assertEqual(result["marks"], [12])
            run(sys.executable, installed/"recording/verify.py")


if __name__ == "__main__":
    unittest.main()
