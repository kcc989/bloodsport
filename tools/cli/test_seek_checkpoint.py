"""Run a paired benchmark with fresh external projects, including the real native engine."""
import json
from pathlib import Path
import statistics
import subprocess
import tempfile
import unittest

CLI = Path(__file__).with_name("bloodsport").resolve()


class Branches(unittest.TestCase):
    def test_external(self):
        with tempfile.TemporaryDirectory() as root:
            self.compare(Path(root))

    def compare(self, root):
        def call(*args, error=None):
            reply = subprocess.run([CLI, *args], cwd=root, text=True, capture_output=True, timeout=600)
            self.assertEqual(reply.returncode, int(bool(error)), reply.stderr)
            if error:
                self.assertIn(error, reply.stderr)
                self.assertFalse((root / "bad").exists())
            else:
                return json.loads(reply.stdout)

        for name, objective, depth in [("physics", "ascent", 12), ("rail", "turnaround", 5)]:
            config = call("new", name, "--template", name)
            args = ["seek", "--project", name, "--objective", objective, "--steps", str(depth),
                    "--policy", "breadth", "--seed", "3", "--seed", "5"]
            if name == "physics":
                call("build", "--project", name, "--target", "native", "--output", "native")
                args += ["--build", "native"]
            else:
                args += ["--isolated", "--capture"]
            observations = {}
            for iteration in range(3):
                for mode in (["fresh", "checkpoint"] if iteration % 2 == 0 else ["checkpoint", "fresh"]):
                    out = root / f"{name}-{iteration}-{mode}"
                    result = call(*args, *(["--checkpoint"] if mode == "checkpoint" else []), "--output", out)
                    for index, entry in enumerate(result["results"]):
                        self.assertTrue(entry["verified"] and entry["reached"])
                        run = out / str(index)
                        baseline = root / f"{name}-0-fresh" / str(index)
                        for file in ("trace.json", "actions.json", "trials.json", "checks.json"):
                            self.assertEqual((run / file).read_bytes(), (baseline / file).read_bytes())
                        self.assertNotIn(b"snapshot", (run / "trials.json").read_bytes())
                        measure = dict(result["measurements"][index])
                        elapsed = measure.pop("elapsed_ns")
                        self.assertGreater(elapsed, 0)
                        paths = entry["transitions"]
                        self.assertEqual(measure["explored_paths"], paths)
                        self.assertEqual(measure["processes"], 1 if mode == "checkpoint" and name == "physics" else paths)
                        if mode == "checkpoint":
                            self.assertGreater(measure["restored"], 0)
                            self.assertEqual(paths, measure["executed_inputs"])
                        else:
                            self.assertGreater(measure["executed_inputs"], paths)
                        sample = observations.setdefault((index, mode), (measure, []))
                        self.assertEqual(sample[0], measure)
                        sample[1].append(elapsed)
            for (index, mode), (measure, times) in observations.items():
                print(json.dumps(dict(app=name, mode=mode, seed=(3, 5)[index],
                                      median_ms=statistics.median(times)/1e6, **measure)))
            config["search"]["checkpoint"] = "obsolete"
            (root / name / "bloodsport.json").write_text(json.dumps(config))
            call(*args, "--checkpoint", "--output", "bad", error="checkpoint schema")


if __name__ == "__main__":
    unittest.main()
