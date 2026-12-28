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

    def test_reduce(self):
        self.call("build", *self.project, "--output", "bin")
        config = self.config
        case = config["scenarios"]["weights"]
        # Move the failure to tick 4. A direct jump to the failing input also
        # breaks the assertion but changes changed_mode and is not equivalent.
        case["inputs"][1]["policy"]["capacity_weight"] = 5
        case["inputs"][:0] = [case["inputs"][2]] * 3
        for rule in case["expect"]:
            rule["tick"] += 3
        (self.root / "suite").write_text(json.dumps(config))
        adapter = "bin/station-router"
        self.call("play", "--adapter", adapter, "--suite", "suite", "--scenario", "weights",
                  "--on-failure", "failure", code=1)
        args = ["reduce", "--adapter", adapter, "--bundle", "failure"]
        report = json.loads(self.call(*args, "--output", "reduced"))
        self.assertEqual(report["kept"], [3, 4])
        self.assertEqual(report["reduced_tick"], 1)
        reduced = self.root / "reduced"
        saved = json.loads((reduced / "case.json").read_text())["scenarios"]["weights"]
        self.assertEqual(saved["inputs"], case["inputs"][3:5])
        self.assertEqual(saved["expect"][-1], dict(case["expect"][2], tick=1))
        self.assertIn("verified 2", self.call("replay", "reduced/trace.json", "--adapter", adapter))
        self.assertIn("routing.choice mismatch at tick 1", self.call(
            "play", "--adapter", adapter, "--suite", "reduced/case.json", "--scenario", "weights", code=1))
        limited = json.loads(self.call(*args, "--output", "limited", "--attempts", "1"))
        self.assertEqual(limited["kept"], list(range(7)))
        self.call("reduce", "--adapter", CLI, "--bundle", "failure", "--output", "bad", code=1)
        self.call(*args, "--attempts", "65", "--output", "bad", code=1)
        source = self.root / "failure/trace.json"
        original = json.loads(source.read_text())
        original["ticks"][4]["state_hash"]["lo"] ^= 1
        source.write_text(json.dumps(original))
        self.assertIn("did not replay exactly", self.call(*args, "--output", "bad", code=1))
        self.assertFalse((self.root / "bad").exists())

    def test_generate(self):
        self.call("test", *self.project, "--scenario", "weights", "--record", "trace")
        trace = json.loads((self.root / "trace").read_text())
        trace["ticks"][0]["snapshot"]["payload"] = '"private snapshot"'
        trace["trace_schema"]["private"] = "local metadata"
        (self.root / "trace").write_text(json.dumps(trace))
        args = ["scenario", "trace", "--name", "priority", "--through", "1",
                "--stream", "routing.choice", "--stream", "routing.eligible"]
        result = json.loads(self.call(*args, "--output", "priority.json"))
        self.assertEqual((result["inputs"], result["assertions"]), (2, 4))
        path = self.root / "priority.json"
        self.assertNotIn("private snapshot", path.read_text())
        self.assertNotIn("local metadata", path.read_text())
        suite = json.loads(path.read_text())
        case = suite["scenarios"]["priority"]
        self.assertEqual(case["inputs"], trace["inputs"][:2])
        self.assertEqual({c["stream"] for c in case["expect"]}, {"routing.choice", "routing.eligible"})
        self.call("build", *self.project, "--output", "bin")
        self.call("play", "--adapter", "bin/station-router", "--suite", path, "--scenario", "priority")
        self.call(*args, "--output", path, code=1)
        self.call(*args, "--stream", "unknown", "--output", "bad", code=1)
        self.call("scenario", "trace", "--name", "priority", "--through", "4",
                  "--stream", "routing.choice", "--output", "bad", code=1)
        trace["ticks"][0]["streams"][0]["tick"] = 7
        (self.root / "trace").write_text(json.dumps(trace))
        self.call(*args, "--output", "bad", code=1)
        self.assertFalse((self.root / "bad").exists())

    def test_benchmark(self):
        report = json.loads(self.call("bench", *self.project, "--scenario", "weights", "--repeat", "3"))
        self.assertEqual(len(report["samples_ns"]), 3)
        self.assertEqual(report["workload"]["observations"], 20)
        self.assertEqual(report["workload"]["streams"]["routing.eligible"],
                         dict(samples=4, min=0, max=2, last=1))
        self.assertGreater(report["stdout_bytes"], 0)
        self.assertGreater(report["stdin_bytes"], 0)
        (self.root / "bench.json").write_text(json.dumps(report))
        summary = json.loads(self.call("summarize", "bench.json"))
        self.assertEqual(summary[0]["config"]["workload"], report["workload"])

    def test_invalid_weight(self):
        data = self.config["inputs"]
        data[0]["policy"]["capacity_weight"] = 1000001
        (self.root / "bad.json").write_text(json.dumps(data))
        self.call("run", *self.project, "--inputs", "bad.json", "--record", "invalid", code=1)
        self.assertFalse((self.root / "invalid").exists())


if __name__ == "__main__":
    unittest.main()
