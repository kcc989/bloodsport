"""Opt-in black-box failure and comparison checks with the queue project."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import debug_queue
import diagnose

CLI = Path(__file__).resolve().with_name("bloodsport")


class Diagnosis(unittest.TestCase):
    def test_external(self):
        with tempfile.TemporaryDirectory() as tmp:
            debug_queue.run(CLI, Path(tmp) / "queue")

    def test_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def call(*args, status=0):
                p = subprocess.run([CLI, *args], cwd=root, text=True, capture_output=True, timeout=90)
                self.assertEqual(p.returncode, status, p.stderr)
                return p.stdout or p.stderr

            call("new", "a", "--template", "observable")
            config = json.loads(call("new", "b", "--template", "observable"))
            compare = ["diagnose", "a", "b", "--select", "queue.released", "--inputs", "drive"]
            drive = root / "drive"
            drive.write_text(json.dumps([dict(delays=[1], advance=2)]))
            source = root / "b/app/main.blood"
            original = source.read_text()
            source.write_text(original.replace("released.push(due)", "released.push(queue.now)"))
            first = json.loads(call(*compare, "--output", "zero", status=1))
            self.assertEqual((first["first_divergence"]["tick"], first["resume_from"]), (0, 0))
            self.assertIn("new diagnosis", call(*compare, "--output", "zero", status=1))
            invalid = [*compare, "--output", "invalid"]
            self.assertIn("missing registration", call(*invalid, "--select", "missing", status=1))
            self.assertIn("distinct", call(*invalid, "--select", "queue.released", status=1))
            drive.write_text(json.dumps(config["inputs"]))
            source.write_text(original.replace("queue = restored", "queue = restored\n            queue.now += 1"))
            self.assertIn("restored state hash mismatch", call(*invalid, status=1))
            config["trace_schema"]["streams"]["queue.released"]["type"] = "object"
            (root / "b/bloodsport.json").write_text(json.dumps(config))
            self.assertIn("incompatible stream", call(*invalid, status=1))
            self.assertFalse((root / "invalid").exists())

    def test_repeated_and_absent(self):
        def recorded(values, key=1):
            streams = [dict(stream="x", value=v) for v in values]
            return dict(ticks=[dict(input_hash=key, streams=streams)])

        def first(a, b):
            return diagnose.compare((recorded(a), recorded(b)), ["x"])[0]["difference"]

        self.assertEqual(first([True], [1])["path"], (0,))
        self.assertEqual(first([1, 2], [2, 1])["baseline"], 1)
        self.assertEqual(first([], [None])["baseline_length"], 0)
        with self.assertRaisesRegex(ValueError, "no observations"):
            first([], [])
        with self.assertRaisesRegex(ValueError, "input hash"):
            diagnose.compare((recorded([1]), recorded([1], 2)), ["x"])


if __name__ == "__main__":
    unittest.main()
