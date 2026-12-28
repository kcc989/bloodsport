"""Opt-in private Xvfb and native SDL input test after native.sh --build."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().with_name("bloodsport")
ADAPTER = CLI.parent / "players/launch-x11"


class Window(unittest.TestCase):
    def test_actions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # An invalid inherited display cannot be used for any input.
            env = dict(os.environ, DISPLAY=":invalid")
            def invoke(*args, code=0):
                p = subprocess.run([CLI, *args], cwd=root, env=env, capture_output=True,
                                   timeout=90, text=True)
                self.assertEqual(p.returncode, code, p.stderr)
                return p.stdout

            args = ["play", "--adapter", ADAPTER, "--suite", ADAPTER.with_suffix(".json"),
                    "--scenario", "jump", "--assertions", "checks"]
            def check(width):
                (root / "checks").write_text(json.dumps([dict(tick=1, stream="window.width",
                                                               within=[width, width])]))
            check(640)
            result = json.loads(invoke(*args, "--evidence", "good"))
            self.assertEqual(result["assertions"], 7)
            self.assertIn("verified 6", invoke("replay", "good/trace.json", "--adapter", ADAPTER))
            self.assertEqual(len(list((root / "good").glob("*.png"))), 5)
            check(512)
            invoke(*args, "--evidence", "bad", code=1)
            text = (root / "bad/timeline.html").read_text()
            self.assertIn("Fail · window.width", text)
            self.assertIn("0001.png", text)
            self.assertIn("First failure at input 1", text)
            checks = json.loads((root / "bad/checks.json").read_text())
            self.assertEqual(checks["assertions"][-1]["actual"], [640])


if __name__ == "__main__":
    unittest.main()
