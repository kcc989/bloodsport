"""Opt-in checks after the sandbox and input probe builds in players/README.md."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().with_name("bloodsport")
PLAYERS = CLI.parent / "players"


class Apps(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def command(self, *args, code=0):
        p = subprocess.run([CLI, *args], cwd=self.root, capture_output=True, text=True, timeout=90)
        self.assertEqual(p.returncode, code, p.stderr)
        return p.stdout if not code else p.stderr

    def check_profile(self, name, count, captured):
        result = json.loads((self.root / name / "profile.json").read_text())
        self.assertEqual(result["format"], "bloodsport.play-profile.1")
        rows = result["samples"]
        self.assertEqual([r["tick"] for r in rows], list(range(count)))
        self.assertEqual(result["slowest_tick"], max(rows, key=lambda r: r["action_ns"])["tick"])
        self.assertTrue(all((r["screenshot_ns"] is not None) == captured for r in rows))

    def test_cross_host(self):
        self.assertIn("sandbox-native", json.loads(self.command("describe"))["players"])
        args = ["play", "--suite", PLAYERS / "sandbox.json", "--scenario", "impulse"]
        for host in ["sandbox", "sandbox-native"]:
            result = self.command(*args, "--adapter", PLAYERS / host, "--evidence", host)
            self.assertEqual(json.loads(result)["assertions"], 9)
            self.check_profile(host, 5, host == "sandbox")
        for source, dest in [("sandbox", "sandbox-native"), ("sandbox-native", "sandbox")]:
            result = self.command("replay", source + "/trace.json", "--adapter", PLAYERS / dest)
            self.assertIn("verified 5", result)
        extra = [dict(tick=3, stream="sim.frame", within=[0, 11])]
        (self.root / "limit.json").write_text(json.dumps(extra))
        failure = self.command(*args, "--adapter", PLAYERS / "sandbox-native", "--assertions",
                               "limit.json", "--on-failure", "failed", code=1)
        self.assertIn("sim.frame mismatch at tick 3", failure)
        saved = json.loads((self.root / "failed/case.json").read_text())
        self.assertEqual(saved["scenarios"]["impulse"]["expect"][-1], extra[0])

    def test_probe(self):
        adapter = PLAYERS / "input-probe"
        result = self.command("play", "--adapter", adapter, "--suite", adapter.with_suffix(".json"),
                              "--scenario", "backlog", "--evidence", "input")
        self.assertEqual(json.loads(result)["assertions"], 10)
        self.check_profile("input", 6, True)
        self.assertIn("verified 6", self.command("replay", "input/trace.json", "--adapter", adapter))


if __name__ == "__main__":
    unittest.main()
