"""Run outside the source checkout. Requires Blood and Pillow."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from PIL import Image

CLI = Path(__file__).resolve().with_name("bloodsport")


class Rail(unittest.TestCase):
    def test_crossing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def call(*args, ok=True):
                p = subprocess.run([CLI, *args], cwd=root, capture_output=True, text=True)
                self.assertEqual(p.returncode, 0 if ok else 1, p.stderr)
                return p.stdout if ok else p.stderr

            match = json.loads(call("api", "--search", "bs_clock.advance", "--limit", "1"))
            self.assertEqual([s["name"] for s in match["symbols"]], ["bs_clock.advance"])
            examples = json.loads(call("api", "--examples", "--package", "bs_clock"))
            self.assertIn("examples/custom-world", [e["path"] for e in examples["examples"]])
            config = json.loads(call("new", "rail", "--template", "rail"))
            project = ("--project", "rail", "--isolated")
            registration = root / "rail/bloodsport.json"
            self.assertEqual(json.loads(call("schema", "inputs", "--project", "rail"))["maxItems"], 64)
            self.assertIn("app/world.blood", call("api", "--workspace", "rail", "--search", "rail.advance"))
            call("check", *project)
            call("test", *project)
            summary = call("run", *project, "--record", "run.json")
            self.assertLess(len(summary), 2048)
            self.assertIn("verified 6 ticks", call("replay", "run.json", *project))
            scenario = ("test", *project, "--scenario", "crossing")
            self.assertEqual(json.loads(call(*scenario, "--evidence", "trip"))["assertions"], 8)
            trip = root / "trip"
            trace = trip / "trace.json"
            rows = call("inspect", trace, "--stream", "train.block")
            self.assertEqual([json.loads(s)["value"] for s in rows.splitlines()], [0, 3, 5, 6, 10, 11])
            self.assertIn("verified 3 ticks", call("replay", trace, *project, "--from-tick", "3"))
            checks = json.loads((trip / "checks.json").read_text())
            decoded = set()
            for i in range(6):
                png = trip / f"{i:04d}.png"
                self.assertEqual(hashlib.sha256(png.read_bytes()).hexdigest(), checks["screenshots_sha256"][png.name])
                with Image.open(png) as image:
                    self.assertEqual(image.size, (648, 324))
                    self.assertEqual(image.getpixel((59*6+3, 25*6+3)), (255,71,93) if i < 3 else (75,234,176))
                    decoded.add(image.tobytes())
            self.assertEqual(len(decoded), 6)
            self.assertNotIn("display.pixels", (trip / "timeline.html").read_text())
            config["scenarios"]["crossing"]["inputs"][3]["green"] = False
            registration.write_text(json.dumps(config))
            self.assertIn("train.block mismatch at tick 3", call(*scenario, "--on-failure", "bad", ok=False))
            html = (root / "bad/timeline.html").read_text()
            self.assertIn("First failure at input 3", html)
            self.assertIn("0003.png", html)
            self.assertIn("verified 6 ticks", call("replay", "bad/trace.json", *project))
            config["indexed_frame"]["palette"][0] = "000000"
            registration.write_text(json.dumps(config))
            self.assertIn("indexed_frame differs", call("replay", trace, *project, ok=False))
            (root / "too-many.json").write_text(json.dumps(config["inputs"] * 11))
            self.assertIn("1..64 inputs", call("run", *project, "--inputs", "too-many.json", ok=False))


if __name__ == "__main__":
    unittest.main()
