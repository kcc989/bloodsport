"""Run with the built native draw binary and a working wgpu adapter."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().with_name("bloodsport")


class Capture(unittest.TestCase):
    def test_readback(self):
        with tempfile.TemporaryDirectory() as tmp:
            def run(*args, ok=True):
                proc = subprocess.run([CLI, *args], cwd=tmp, text=True, capture_output=True)
                self.assertEqual(proc.returncode, 0 if ok else 1, proc.stderr)
                return json.loads(proc.stdout) if proc.stdout else proc.stderr

            inputs = Path(tmp) / "input.json"
            inputs.write_text("[[0,0],[639,399],[0,0]]")
            trace = run("capture", "--inputs", inputs, "--output", "first")
            self.assertEqual(len(trace["frames"]), 3)
            self.assertEqual(trace["unique_decoded_frames"], 2)
            self.assertTrue(all(t["draw_through_readback_ns"] > 0 for t in trace["frames"]))
            run("capture", "--inputs", "first/manifest.json", "--output", "second")
            self.assertEqual(run("compare", "first", "second")["differences"], [])
            manifest = Path(tmp) / "second/manifest.json"
            data = json.loads(manifest.read_text())
            data["frames"][0], data["frames"][1] = data["frames"][1], data["frames"][0]
            manifest.write_text(json.dumps(data))
            diff = run("compare", "first", "second", ok=False)
            self.assertEqual([row["frame"] for row in diff["differences"]], [0, 1])
            self.assertGreater(diff["differences"][0]["changed_pixels"], 0)
            images = list(manifest.parent.glob("*.png"))
            images[0].write_bytes(images[1].read_bytes())
            self.assertIn("hash mismatch", run("compare", "first", "second", ok=False))
            inputs.write_text("[[640,0]]")
            self.assertIn("integer pairs", run("capture", "--inputs", inputs, "--output", "bad", ok=False))


if __name__ == "__main__":
    unittest.main()
