"""Opt-in sandbox probes, exact replay and replayable numeric assertion failures."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().with_name("bloodsport")
PLAYERS = CLI.parent / "players"
BUILD = CLI.parents[2] / "target/terrain-probe"


class Terrain(unittest.TestCase):
    def test_overlap(self):
        from manifolds import matches
        # First item can use either candidate but second must use the first.
        self.assertTrue(matches([0, 1], [0, -1], lambda a, b: abs(a - b) <= 1))
        self.assertFalse(matches([1, 1], [1, 5], lambda a, b: abs(a - b) <= 1))

    def test_measurements(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            def invoke(*args, code=0):
                p = subprocess.run([CLI, *args], cwd=root, text=True, capture_output=True, timeout=60)
                self.assertEqual(p.returncode, code, p.stderr)
                return p.stderr if code else p.stdout

            extra = [{"tick": 2, "stream": "contact.separation", "within": [-0.0001, 0.0]}]
            (root / "strict.json").write_text(json.dumps(extra))
            suite = PLAYERS / "terrain-web.json"
            observed = []
            for name in ["terrain-native", "terrain-web"]:
                adapter = PLAYERS / name
                args = ["play", "--scenario", "landing", "--adapter", adapter, "--suite"]
                report = invoke(*args, suite, "--evidence", name)
                self.assertEqual(json.loads(report)["assertions"], 16)
                trace = json.loads((root / name / "trace.json").read_text())
                observed.append(trace["ticks"])
                self.assertEqual(trace["adapter_sha256"], hashlib.sha256(adapter.read_bytes()).hexdigest())
                web = name == "terrain-web"
                binary = BUILD / ("web/drop.wasm" if web else "drop.so")
                hashes = trace["provenance"]["sha256"]
                for file in [binary, BUILD / "web/terrain.bpsc"]:
                    self.assertEqual(hashes[file.name], hashlib.sha256(file.read_bytes()).hexdigest())
                if web:
                    self.assertTrue(trace["provenance"]["chromium"])
                    self.assertIn("solver.wasm", hashes)
                failed = root / (name + "-failure")
                error = invoke(*args, suite, "--assertions", "strict.json", "--on-failure", failed, code=1)
                self.assertIn("contact.separation mismatch at tick 2", error)
                self.assertEqual(json.loads((failed / "trace.json").read_text()), trace)
                self.assertIn("verified 5", invoke("replay", failed / "trace.json", "--adapter", adapter))
                self.assertIn("mismatch at tick 2", invoke(*args, failed / "case.json", code=1))
            self.assertEqual(*observed)
            args = ["manifolds", "terrain-native/trace.json", "sample.json", "--graph", "terrain.bpsc"]
            def compare(dest, *flags, code=0):
                (root / "sample.json").write_text(json.dumps(trace))
                return invoke(*args, "--output", dest, *flags, code=code)

            self.assertTrue(json.loads(compare("exact"))["exact"])
            groups = next(row["value"] for row in trace["ticks"][3]["streams"]
                          if row["stream"] == "contact.manifolds")
            self.assertEqual(sum(map(len, groups)), 8)
            groups.reverse()
            for group in groups:
                group.reverse()
            self.assertTrue(json.loads(compare("permuted"))["exact"])
            groups[-1][-1]["friction"] += 0.00001
            compare("strict", code=1)
            self.assertIn("First failure at input 3", (root / "strict/timeline.html").read_text())
            result = json.loads(compare("tolerant", "--atol", "0.00002"))
            self.assertFalse(result["exact"])
            self.assertIsNone(result["first_failure"])
            compare("too-small", "--atol", "0.000001", code=1)
            groups[0].append(groups[1].pop())
            compare("regrouped", "--atol", "0.00002", code=1)
            trace["provenance"]["sha256"]["terrain.bpsc"] = "0" * 64
            self.assertIn("graph", compare("wrong-scene", code=1))

            self.assertIn("verified 5", invoke("replay", "terrain-web/trace.json", "--adapter",
                                               PLAYERS / "terrain-native"))


if __name__ == "__main__":
    unittest.main()
