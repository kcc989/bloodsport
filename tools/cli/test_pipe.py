"""Opt-in actual Chromium sequence, local input and export checks after terrain/build.py."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from PIL import Image, PngImagePlugin

CLI = Path(__file__).resolve().with_name("bloodsport")
WEB = CLI.parent / "players/terrain-web"
SUITE = WEB.with_suffix(".json")
NATIVE = CLI.parent / "players/terrain-native"


class Canvas(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def call(self, *args, status=0):
        p = subprocess.run([CLI, *args], cwd=self.root, capture_output=True, timeout=90, text=True)
        self.assertEqual(p.returncode, status, p.stderr)
        return p.stdout if not status else p.stderr

    def read(self, path):
        return json.loads((self.root / path).read_text())

    def test_pipeline(self):
        self.assertIn(WEB.name, json.loads(self.call("describe"))["pipeline_players"])
        record = ["record", "--adapter", WEB, "--suite", SUITE, "--fps", "30"]
        self.call(*record, "--frames", "30", "--output", "serial")
        self.call(*record, "--frames", "30", "--pipeline", "3", "--output", "live")
        self.call(*record, "--frames", "30", "--pipeline", "2", "--output", "buffered")
        for name, method in (("live", "toBlob"), ("buffered", "toDataURL")):
            profile = self.read(name + "/profile.json")
            self.assertEqual(profile["readback"], method)
            self.assertEqual(self.read(name + "/trace.json")["provenance"]["readback"], method)
            for index, row in enumerate(profile["samples"]):
                self.assertEqual(row["sim_frame"], (index+1)*2)
                self.assertGreaterEqual(row["canvas_encode_ms"], 0)
                png = (self.root / name / f"{index:04d}.png").read_bytes()
                self.assertEqual(row["png_sha256"], hashlib.sha256(png).hexdigest())
        live = self.read("live/sequence.json")
        self.assertEqual((live["mode"], live["pipeline"], live["distinct_frames"]), ("live", 3, 30))
        self.assertEqual(live["late_frames"], sum(r["received_ns"] > (i+1)*10**9//30
                                                   for i, r in enumerate(live["frames"])))
        for i, row in enumerate(live["frames"]):
            self.assertGreater(row["latency_ns"], 0)
            self.assertGreaterEqual(row["start_ns"], i*10**9//30)
            if i >= 3:
                self.assertGreaterEqual(row["start_ns"], live["frames"][i-3]["received_ns"])
        export = ["export-session", "--session", "live"]
        self.call(*export, "--inputs-from", SUITE, "--include-frames", "--output", "public")
        self.assertEqual(self.read("public/inputs.json"), ["push-pair"] + ["pair"]*29)
        manifest = self.read("public/manifest.json")
        for name, digest in manifest["files_sha256"].items():
            self.assertEqual(hashlib.sha256((self.root / "public" / name).read_bytes()).hexdigest(), digest)
        self.call(*record, "--inputs", "public/inputs.json", "--offline", "--pipeline", "4",
                  "--output", "offline")
        offline = self.read("offline/sequence.json")
        self.assertEqual(offline["mode"], "offline")
        worker = self.read("offline/profile.json")
        self.assertEqual((worker["readback"], worker["depth"]), ("worker", 4))
        ticks = self.read("offline/trace.json")["ticks"]
        self.assertEqual(len(worker["samples"]), len(ticks))
        for sample, frame, tick in zip(worker["samples"], offline["frames"], ticks, strict=True):
            self.assertEqual(frame["input_hash"], tick["input_hash"])
            self.assertEqual(sample["png_sha256"], frame["png_sha256"])
            self.assertEqual(sample["sim_frame"], (tick["tick"]+1)*2)
        self.assertFalse({"all_slots_met", "distinct_per_second", "late_frames", "requested_fps"} & offline.keys())
        self.assertNotIn("deadline_ns", offline["frames"][0])
        for other in ("serial", "offline", "buffered"):
            self.assertEqual(self.read(other + "/trace.json")["ticks"], self.read("live/trace.json")["ticks"])
            self.assertEqual([row["rgba_sha256"] for row in self.read(other + "/sequence.json")["frames"]],
                             [row["rgba_sha256"] for row in live["frames"]])
        self.assertIn("verified 30", self.call("replay", "offline/trace.json", "--adapter", NATIVE))
        self.call(*record, "--frames", "3", "--offline", "--require-cadence", "--output", "x", status=1)
        self.call(*record, "--frames", "3", "--pipeline", "2", "--breakpoint",
                  '{"stream":"sim.frame","values":[1]}', "--output", "x", status=1)
        (self.root / "bad").write_text('["unregistered"]')
        self.call(*record, "--inputs", "bad", "--pipeline", "2", "--output", "x", status=1)
        self.assertFalse((self.root / "x").exists())

    def test_privacy(self):
        (self.root / "repeat").write_text('["observe","observe"]')
        self.call("record", "--adapter", WEB, "--suite", SUITE, "--fps", "60", "--inputs",
                  "repeat", "--require-cadence", "--pipeline", "2", "--output", "test", status=1)
        self.assertEqual(self.read("test/sequence.json")["distinct_frames"], 1)
        folder = self.root / "test"
        (folder / ".env").write_text("private")
        (folder / "timeline.html").write_text("private")
        trace = self.read("test/trace.json")
        trace["inputs"][0] = "private"
        trace["ticks"][0]["snapshot"]["payload"] = "private"
        (folder / "trace.json").write_text(json.dumps(trace))
        info = PngImagePlugin.PngInfo()
        info.add_text("comment", "private")
        frame = folder / "0000.png"
        Image.new("RGBA", (1, 1), (42, 45, 67, 0)).save(frame, pnginfo=info)
        checks = self.read("test/checks.json")
        checks["screenshots_sha256"][frame.name] = hashlib.sha256(frame.read_bytes()).hexdigest()
        (folder / "checks.json").write_text(json.dumps(checks))
        args = ["export-session", "--session", folder]
        self.call(*args, "--output", "safe")
        self.assertEqual([p.name for p in (self.root / "safe").iterdir()], ["manifest.json"])
        self.assertNotIn("private", (self.root / "safe/manifest.json").read_text())
        self.call(*args, "--inputs-from", SUITE, "--output", "x", status=1)
        self.call(*args, "--include-frames", "--output", "pictures")
        with Image.open(self.root / "pictures/0000.png") as image:
            self.assertFalse(image.info)
            self.assertEqual(image.getpixel((0,0)), (0,0,0,0))
        frame.rename(self.root / "copy.png")
        frame.symlink_to(self.root / "copy.png")
        self.call(*args, "--output", "x", status=1)
        self.assertFalse((self.root / "x").exists())


if __name__ == "__main__":
    unittest.main()
