"""Real Chromium software WebGPU scenarios. Build both browser applications first."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
CLI = HERE / "bloodsport"
PLAYERS = HERE / "players"


class Play(unittest.TestCase):
    def test_scenarios(self):
        with tempfile.TemporaryDirectory() as tmp:
            def run(*args, ok=True):
                proc = subprocess.run([CLI, *args], cwd=tmp, text=True, capture_output=True, timeout=120)
                self.assertEqual(proc.returncode, 0 if ok else 1, proc.stderr)
                return proc.stdout if ok else proc.stderr

            for name, scenario, count in (("launch", "jump", 10), ("relay", "delivery", 11)):
                adapter = PLAYERS / name
                trace = name + ".json"
                output = run("play", "--adapter", adapter, "--scenario", scenario,
                             "--suite", adapter.with_suffix(".json"), "--record", trace,
                             "--on-failure", "unused", "--evidence", name + "-shots")
                evidence = Path(tmp) / (name + "-shots")
                self.assertTrue((evidence / "0000.png").is_file())
                self.assertEqual(json.loads((evidence / "trace.json").read_text()),
                                 json.loads((Path(tmp) / trace).read_text()))
                self.assertIn("0 failures", (evidence / "timeline.html").read_text())
                self.assertEqual(json.loads(output)["assertions"], count)
                self.assertFalse((Path(tmp) / "unused").exists())
                self.assertIn("verified", run("replay", trace, "--adapter", adapter))

            # Remove the actual key press, leave the application and assertions untouched.
            config = json.loads((PLAYERS / "launch.json").read_text())
            config["scenarios"]["jump"]["inputs"][1] = "settle"
            (Path(tmp) / "no-key.json").write_text(json.dumps(config))
            failure = run("play", "--adapter", PLAYERS / "launch", "--scenario", "jump",
                          "--suite", "no-key.json", "--on-failure", "failed", ok=False)
            self.assertIn("scene.position mismatch at tick 1", failure)
            saved = Path(tmp) / "failed"
            self.assertEqual(json.loads((saved / "case.json").read_text()), config)
            self.assertIn("tick 1", (saved / "failure.json").read_text())
            self.assertIn("First failure at input 1", (saved / "timeline.html").read_text())
            self.assertIn("Fail · scene.position", (saved / "timeline.html").read_text())
            row = run("inspect", saved / "trace.json", "--stream", "scene.position", "--ticks", "1:1")
            self.assertEqual(json.loads(row)["value"], "ground")
            self.assertIn("verified 7", run("replay", saved / "trace.json", "--adapter", PLAYERS / "launch"))


if __name__ == "__main__":
    unittest.main()
