"""Opt-in readback proof. Requires WebGPU Chromium, Pillow, LLVM and wgpu-native."""
from pathlib import Path
import json
import subprocess
import tempfile
import unittest
import sys

sys.dont_write_bytecode = True
from failure_pixels import raster_policy

CLI = Path(__file__).resolve().with_name("bloodsport")


class FailurePixels(unittest.TestCase):
    def test_budget(self):
        def check(mode="bounded", record="same", delta=1, count=1, alpha=False):
            before = bytes(16000)
            after = bytearray(before)
            for i in range(count):
                after[4*i + (3 if alpha else 0)] = delta
            metrics = dict(included_pixels=4000, max_channel_delta=delta, exact_changes=count)
            return raster_policy(mode, metrics, record, "same", before, after)
        self.assertTrue(check()["accepted"])
        self.assertFalse(check()["exact"])
        for options in (dict(mode="exact"), dict(record="different"), dict(record=None),
                        dict(delta=2), dict(count=2), dict(alpha=True)):
            self.assertFalse(check(**options)["accepted"])

    def test_readback(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)

            def call(*args, code):
                p = subprocess.run([CLI, *args], cwd=temp, capture_output=True, text=True)
                self.assertEqual(p.returncode, code, p.stderr)
                return json.loads(p.stdout) if p.stdout else p.stderr

            data = call("new", "app", "--template", "graphics", code=0)
            data["explorer"]["ranges"]["x"] = [0, 400]
            (root / "app/bloodsport.json").write_text(json.dumps(data))
            commands = [dict(steps=1, move=[x,150]) for x in (100, 200, 300, 500, 250)]
            (root / "commands").write_text(json.dumps(commands))
            explore = ["explore", "--project", "app", "--inputs", "commands", "--capture-failure",
                       "--on-failure", "case", "--profile-frames"]
            self.assertIn("128", call(*explore, "129", code=1))
            report = call(*explore, "2", code=1)
            self.assertEqual(report["reduced_length"], 1)
            self.assertEqual(len(report["profile"]["samples"]), 2)
            self.assertEqual(report["capture"]["tick"], 1)
            args = ["reproduce", "--project", "app", "--bundle", "case"]
            first = call(*args, "--pixels", "pass", "--output", "one", code=0)
            self.assertTrue(first["pixel_match"])
            # Identical motion with a deliberate native-only color regression.
            path = root / "app/app/lib.blood"
            path.write_text(path.read_text().replace("0.0, 1.0, 0.8", "1.0, 0.0, 0.8"))
            bad = call(*args, "--pixels", "fail", "--output", "two", code=1)
            self.assertFalse(bad["pixel_match"])
            self.assertIsNone(bad["difference"])
            metrics = json.loads((root / "fail/manifest.json").read_text())["metrics"]
            self.assertGreater(metrics["interior_pixels"], 1000)
            self.assertTrue((root / "fail/diff.png").is_file())
            (root / "case/browser.png").write_bytes(b"changed")
            message = call(*args, "--pixels", "altered", "--output", "three", code=1)
            self.assertIn("does not match", message)


if __name__ == "__main__":
    unittest.main()
