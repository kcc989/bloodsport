"""Opt-in live recording through Chromium and a built Relay, outside the checkout."""
import hashlib
import json
from pathlib import Path
import select
import subprocess
import tempfile
import unittest

from PIL import Image

CLI = Path(__file__).resolve().with_name("bloodsport")
PLAYER = CLI.parent / "players/relay-live"
RECORD = [CLI, "record", "--adapter", PLAYER, "--suite", PLAYER.with_suffix(".json"), "--output"]


class Record(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def run_cli(self, *args, status=0, script=None):
        result = subprocess.run([CLI, *args], cwd=self.root, input=script, text=True,
                                timeout=100, capture_output=True)
        self.assertEqual(result.returncode, status, result.stderr)
        return result

    def test_external_player_guards(self):
        player = self.root / "external"
        player.write_text(f"""#!/usr/bin/env python3
import os, sys
from pathlib import Path
from PIL import Image
sys.path.insert(0, {str(PLAYER.parent)!r})
from transport import emit
assert sys.argv[1:] == ["--interactive"]
def step(action):
    assert action == "go"
    return {{"signal": 5}}, lambda path: Image.new("RGB", (4, 4), "red").save(path)
emit("external.v1", dict(commands=(line.strip() for line in sys.stdin)), step)
Image.new("RGB", (4, 4), "blue").save(Path(os.environ["BLOODSPORT_PLAY_FRAMES"]) / "0000.png")
""")
        player.chmod(0o700)
        suite = dict(name="external", trace_schema=dict(id="external.v1", streams={
            "signal": dict(kind="event", type="integer", per_tick=True)}),
            record_actions={"go":[dict(stream="signal", values=[5])]})
        (self.root / "suite.json").write_text(json.dumps(suite))
        for folder, command, error in [
                ("changed", dict(input="go"), "changed a recorded frame"),
                ("unknown", dict(input="missing"), "registered input"),
                ("override", dict(input="go", expect=[dict(tick=0)]), "assigns assertion ticks")]:
            result = self.run_cli("record", "--adapter", player, "--suite", "suite.json",
                                  "--output", folder, script=json.dumps(command), status=1)
            self.assertIn(error, result.stderr)
            self.assertFalse((self.root / folder / "trace.json").exists())
            self.assertNotIn('"event":"finished"', result.stdout)

    def test_live(self):
        self.assertIn("relay-live", json.loads(self.run_cli("describe").stdout)["record_players"])
        folder = self.root / "good"
        with subprocess.Popen([*RECORD, "good"], cwd=self.root, text=True,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            def response(request=None):
                if request:
                    print(json.dumps(request), file=proc.stdin, flush=True)
                self.assertTrue(select.select([proc.stdout], [], [], 55)[0])
                return json.loads(proc.stdout.readline())

            try:
                ready = response()
                self.assertEqual(ready["event"], "ready")
                self.assertIn("key-jump", ready["actions"])
                self.assertIsNone(response({"op":"get"})["sample"])
                states, images, pixels = [], {}, set()
                actions = ["observe", "route", "pause", "resume", "key-jump", "reset"]
                for i, action in enumerate(actions):
                    request = dict(input=action)
                    if action == "key-jump":
                        request["expect"] = [dict(stream="mission.jumps", values=[1])]
                    sample = response(request)["sample"]
                    self.assertEqual(response({"op":"get"})["sample"], sample)
                    self.assertEqual((sample["tick"], sample["action"]), (i, action))
                    self.assertTrue(all(row["pass"] for row in sample["checks"]))
                    states.append({s["stream"]:s["value"] for s in sample["observations"]})
                    frame = folder / sample["frame"]
                    images[frame.name] = hashlib.sha256(frame.read_bytes()).hexdigest()
                    self.assertEqual(images[frame.name], sample["frame_sha256"])
                    with Image.open(frame) as shot:
                        self.assertEqual(shot.size, (1000, 760))
                        pixels.add(hashlib.sha256(shot.crop((240, 240, 760, 465)).tobytes()).digest())
                self.assertEqual(response({"op":"finish"})["failures"], 0)
                self.assertEqual(proc.wait(timeout=15), 0)
            finally:
                proc.stdin.close()
        self.assertGreaterEqual(len(pixels), 3)
        self.assertEqual(len({s["mission.tick"] for s in states[1:4]}), 1)
        self.assertGreater(states[4]["mission.tick"], states[3]["mission.tick"])
        self.assertEqual(states[4]["mission.jumps"], 1)
        self.assertEqual(json.loads((folder / "checks.json").read_text())["screenshots_sha256"], images)
        self.assertEqual(len(json.loads((folder / "profile.json").read_text())["samples"]), 6)
        trace = json.loads((folder / "trace.json").read_text())
        self.assertEqual(trace["inputs"], actions)
        self.assertIn("mission.wasm", trace["provenance"]["sha256"])
        self.assertIn("verified 6", self.run_cli("replay", "good/trace.json", "--adapter", PLAYER).stdout)

    def test_failure(self):
        script = '{"input":"observe"}\n{"input":"route"}\n{"input":"jump","expect":[{"stream":"mission.jumps","values":[2]}]}\n'
        result = self.run_cli(*RECORD[1:], "bad", script=script, status=1)
        self.assertEqual(json.loads(result.stdout.splitlines()[-1])["failures"], 1)
        folder = self.root / "bad"
        row = json.loads((folder / "checks.json").read_text())["assertions"][-1]
        self.assertEqual((row["stream"], row["actual"], row["pass"]), ("mission.jumps", [1], False))
        self.assertIn("First failure at input 2", (folder / "timeline.html").read_text())
        error = "mission.jumps mismatch at tick 2"
        self.assertIn(error, (folder / "failure.json").read_text())
        self.assertIn("verified 3", self.run_cli("replay", "bad/trace.json", "--adapter", PLAYER).stdout)
        rerun = self.run_cli("play", "--suite", "bad/case.json", "--adapter", PLAYER,
                             "--scenario", "session", status=1)
        self.assertIn(error, rerun.stderr)


if __name__ == "__main__":
    unittest.main()
