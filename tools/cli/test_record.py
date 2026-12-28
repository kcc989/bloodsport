"""Recordings of a small local player, then of a built Relay through Chromium, outside the checkout.

Without Relay, run only the class Local."""
import hashlib
import json
from pathlib import Path
import select
import signal
import subprocess
import tempfile
import unittest

from PIL import Image

CLI = Path(__file__).resolve().with_name("bloodsport")
PLAYER = CLI.parent / "players/relay-live"
RECORD = [CLI, "record", "--adapter", PLAYER, "--suite", PLAYER.with_suffix(".json"), "--output"]


# Each action changes one number, which is also the color of the picture.
METER = """#!/usr/bin/env python3
import json
import sys
from PIL import Image
sys.path.insert(0, {folder!r})
from transport import emit
level = 0
def step(action):
    global level
    level = dict(up=level + 1, full=9).get(action, level)
    shade = level * 20
    return dict(level=level, id=1), lambda path: Image.new("RGB", (4, 4), (shade, 0, 0)).save(path)
live = dict(commands=(line.strip() for line in sys.stdin))
emit("meter.v1", live if sys.argv[1:] else json.load(sys.stdin), step)
"""


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def run_cli(self, *args, status=0, script=None):
        result = subprocess.run([CLI, *args], cwd=self.root, input=script, text=True,
                                timeout=100, capture_output=True)
        self.assertEqual(result.returncode, status, result.stderr)
        return result


class Local(Case):
    def record(self, folder, *args, requests=(), status=0):
        player = self.root / "meter"
        player.write_text(METER.format(folder=str(PLAYER.parent)))
        player.chmod(0o700)
        streams = {name: dict(kind="event", type="integer", per_tick=True) for name in ("level", "id")}
        schema = dict(id="meter.v1", streams=streams, objects=dict(meter=["level", "id"]), identities=dict(meter="id"),
                      presets=dict(full=dict(stream="level", value=9, object="meter")))
        rule = [dict(stream="level", within=[0, 100])]
        suite = dict(name="meter", trace_schema=schema, record_pipeline=["meter"], record_sequence={"30": ["wait", "up"]},
                     record_actions=dict(wait=rule, up=rule, full=rule))
        (self.root / "suite.json").write_text(json.dumps(suite))
        script = "".join(json.dumps(request) + "\n" for request in requests)
        result = self.run_cli("record", "--adapter", player, "--suite", "suite.json", "--output", folder, *args,
                              script=script, status=status)
        return [json.loads(line) for line in result.stdout.splitlines()]

    def test_session(self):
        events = self.record("session", "--allow-tuning", requests=[
            dict(input="up", expect=[dict(stream="level", values=[1])]), dict(op="get"),
            dict(op="tune", preset="full", after=0, generation=1), dict(op="object", name="meter", tick=1),
            dict(op="diff", name="meter", before=0, after=1), dict(op="finish")])
        self.assertEqual([row["event"] for row in events], ["ready", "sample", "latest", "sample", "object", "diff", "finished"])
        self.assertEqual(events[0]["actions"], ["wait", "up"])
        self.assertEqual(events[1]["sample"], events[2]["sample"])
        self.assertEqual(events[4]["fields"], dict(level=9, id=1))
        self.assertEqual(events[5]["changes"], dict(level=dict(before=1, after=9)))
        self.assertEqual((events[6]["inputs"], events[6]["failures"]), (2, 0))
        trace = self.root / "session/trace.json"
        self.assertEqual(json.loads(trace.read_text())["inputs"], ["up", "full"])
        self.assertIn("verified 2", self.run_cli("replay", trace, "--adapter", "meter", "--allow-tuning").stdout)

        events = self.record("failed", requests=[dict(input="up", expect=[dict(stream="level", values=[2])])], status=1)
        self.assertEqual(events[-1]["failures"], 1)
        self.assertIn("level mismatch at tick 0", (self.root / "failed/failure.json").read_text())
        events = self.record("stopped", "--breakpoint", '{"stream":"level","values":[2]}', requests=[dict(input="up")] * 5)
        self.assertEqual(events[-1]["breakpoint_tick"], 1)

    def test_sequence(self):
        for folder, options in dict(serial=[], live=["--pipeline", "3"], offline=["--offline", "--pipeline", "4"]).items():
            with self.subTest(folder):
                summary = self.record(folder, "--fps", "30", "--frames", "6", *options)[-1]["sequence"]
                report = json.loads((self.root / folder / "sequence.json").read_text())
                self.assertEqual((summary["distinct_frames"], len(report["frames"])), (6, 6))
                self.assertEqual(summary["mode"], "offline" if folder == "offline" else "live")
                for i, row in enumerate(report["frames"]):
                    self.assertGreater(row["latency_ns"], 0)
                    if folder != "offline":
                        self.assertGreaterEqual(row["start_ns"], i * 10**9 // 30)
                    if i >= summary["pipeline"]:
                        self.assertGreaterEqual(row["start_ns"], report["frames"][i - summary["pipeline"]]["received_ns"])
        (self.root / "same.json").write_text('["wait","wait"]')
        report = self.record("same", "--fps", "30", "--inputs", "same.json", "--require-cadence", status=1)[-1]["sequence"]
        self.assertEqual((report["distinct_frames"], report["all_slots_met"]), (1, False))

    def test_stop(self):
        self.record("first", requests=[dict(input="up")])
        with subprocess.Popen([CLI, "record", "--adapter", "meter", "--suite", "suite.json", "--output", "stopped"], cwd=self.root,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as run:
            self.assertEqual(json.loads(run.stdout.readline())["event"], "ready")
            run.terminate()
            self.assertEqual(run.wait(timeout=20), -signal.SIGTERM)
            self.assertEqual(run.stdout.read(), "")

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


class Record(Case):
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
