"""Standalone native router, snapshot resume and deliberately changed policy."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().with_name("bloodsport")


class Decisions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = json.loads(self.call("new", "router", "--template", "decisions"))
        self.project = ["--project", "router", "--isolated"]

    def call(self, *args, code=0):
        p = subprocess.run([CLI, *args], cwd=self.root, text=True, capture_output=True, timeout=90)
        self.assertEqual(p.returncode, code, p.stderr)
        return p.stdout if not code else p.stderr

    def test_audit(self):
        args = ["test", *self.project, "--scenario", "weights"]
        self.call("test", *self.project)
        result = json.loads(self.call(*args, "--record", "good", "--on-failure", "unused"))
        self.assertEqual(result["assertions"], 5)
        self.assertFalse((self.root / "unused").exists())
        self.assertIn("verified 3", self.call("replay", "good", *self.project, "--from-tick", "1"))
        self.assertIn("verified 1", self.call("replay", "good", *self.project, "--from-tick", "3"))
        sample = json.loads(self.call("inspect", "good", "--stream", "routing.evaluations", "--ticks", "0:0"))
        self.assertEqual([v["reason"] for v in sample["value"]],
                         ["eligible", "eligible", "full", "future", "stale"])

        case = self.config["scenarios"]["weights"]
        case["inputs"][1]["policy"]["capacity_weight"] = 5
        (self.root / "router/bloodsport.json").write_text(json.dumps(self.config))
        error = self.call(*args, "--record", "bad", "--on-failure", "failure", code=1)
        self.assertIn("routing.choice mismatch at tick 1", error)
        failure = self.root / "failure"
        self.assertIn("First failure at input 1", (failure / "timeline.html").read_text())
        saved = json.loads((failure / "trace.json").read_text())
        self.assertEqual(saved, json.loads((self.root / "bad").read_text()))
        self.assertEqual(saved["inputs"], case["inputs"])
        checks = json.loads((failure / "checks.json").read_text())["assertions"]
        self.assertEqual([c["actual"][0]["station"] for c in checks if not c["pass"]], [7])
        self.assertIn("verified 4", self.call("replay", "failure/trace.json", *self.project))
        self.call("build", *self.project, "--output", "bin")
        error = self.call("play", "--adapter", "bin/station-router", "--suite", "failure/case.json",
                          "--scenario", "weights", code=1)
        self.assertIn("routing.choice mismatch at tick 1", error)
        self.call("test", "--on-failure", "invalid", code=2)

    def test_invalid_weight(self):
        data = self.config["inputs"]
        data[0]["policy"]["capacity_weight"] = 1000001
        (self.root / "bad.json").write_text(json.dumps(data))
        self.call("run", *self.project, "--inputs", "bad.json", "--record", "invalid", code=1)
        self.assertFalse((self.root / "invalid").exists())


if __name__ == "__main__":
    unittest.main()
