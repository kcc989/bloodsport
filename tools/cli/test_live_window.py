"""Opt-in private Launch SDL and headless WebGPU recording and reverse replay."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from PIL import Image

CLI = Path(__file__).resolve().with_name("bloodsport")
NATIVE = CLI.parent / "players/launch-live"
WEB = CLI.parent / "players/launch-live-web"
SUITE = NATIVE.with_suffix(".json")
AIR = json.dumps(dict(stream="scene.position", values=["air"]))


class LiveWindow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def cli(self, *args, script=(), status=0):
        result = subprocess.run([CLI, *args], cwd=self.root, env=dict(os.environ, DISPLAY=":invalid"),
                                input="".join(json.dumps(line) + "\n" for line in script),
                                timeout=100, text=True, capture_output=True)
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stderr if status else result.stdout

    def test_cross_replay(self):
        registration = json.loads(self.cli("describe"))
        for player in (NATIVE, WEB):
            self.assertIn(player.name, registration["record_players"])
            self.assertEqual(registration["record_suites"][player.name], SUITE.name)
        script = [dict(input=action) for action in ("settle", "space", "pause", "resume", "click", "settle")]
        script.insert(3, dict(op="snapshot", tick=1))
        traces = []
        for player, other in [(NATIVE, WEB), (WEB, NATIVE)]:
            folder = self.root / player.name
            out = self.cli("record", "--adapter", player, "--suite", SUITE, "--output", folder, script=script)
            rows = [json.loads(line) for line in out.splitlines()]
            self.assertEqual(rows[-1], dict(event="finished", assertions=7, failures=0, inputs=6))
            trace = folder / "trace.json"
            data = json.loads(trace.read_text())
            traces.append(data)
            self.assertEqual(rows[4]["event"], "snapshot")
            self.assertEqual(rows[4]["snapshot"], data["ticks"][1]["snapshot"])
            self.assertEqual(len(list(folder.glob("*.png"))), 6)
            for row in rows:
                if row["event"] != "sample":
                    continue
                sample = row["sample"]
                frame = folder / sample["frame"]
                self.assertEqual(hashlib.sha256(frame.read_bytes()).hexdigest(), sample["frame_sha256"])
                with Image.open(frame) as image:
                    rgb = image.convert("RGB")
                    lit = [y for y in range(rgb.height) if rgb.getpixel((rgb.width//2, y))[1] > 105]
                    self.assertTrue(lit)
                    center = (lit[0] + lit[-1]) / (2*rgb.height)
                    if sample["tick"] in (1, 4):
                        self.assertTrue(.06 < center < .62)
                    elif sample["tick"] != 2:
                        self.assertTrue(.78 < center < .88)
            self.assertIn("verified 6", self.cli("replay", trace, "--adapter", other))
            first = json.loads(self.cli("inspect", trace, "--breakpoint", AIR))
            self.assertEqual(first["tick"], 1)
            self.assertEqual(first["snapshot"], rows[4]["snapshot"])
            later = json.loads(self.cli("inspect", trace, "--breakpoint", AIR, "--ticks", "2:5"))
            self.assertEqual((later["tick"], later["input"]), (4, "click"))
            self.assertIn("no matching", self.cli("inspect", trace, "--breakpoint", AIR,
                                                  "--ticks", "2:3", status=1))
            out = self.cli("inspect", trace, "--timeline", "--ticks", "1:2")
            self.assertEqual([json.loads(line)["input"] for line in out.splitlines()], ["space", "pause"])
        self.assertNotEqual(traces[0]["provenance"]["host"], traces[1]["provenance"]["host"])
        self.assertEqual(traces[0]["ticks"], traces[1]["ticks"])

    def test_breakpoint(self):
        args = ["record", "--adapter", NATIVE, "--suite", SUITE, "--output", "hit", "--breakpoint"]
        self.assertIn("invalid scenario", self.cli(*args, '{"stream":"unknown","values":[]}', status=1))
        self.assertFalse((self.root / "hit").exists())
        script = [dict(input=action) for action in ("settle", "space", "pause", "resume")]
        predicate = json.dumps(dict(stream="scene.status", values=["Paused"]))
        out = self.cli(*args, predicate, script=script)
        rows = [json.loads(line) for line in out.splitlines()]
        self.assertEqual([r["sample"]["breakpoint"] for r in rows[1:-1]], [False, False, True])
        self.assertEqual(rows[-1]["breakpoint_tick"], 2)
        self.assertEqual(json.loads((self.root / "hit/breakpoint.json").read_text()),
                         dict(rule=json.loads(predicate), tick=2))
        self.assertIn("verified 3", self.cli("replay", "hit/trace.json", "--adapter", WEB))


if __name__ == "__main__":
    unittest.main()
