"""Run python3 test_live_tape.py PATH_TO_BUILT_STUDIO. Uses private Xvfb, no screen capture."""
import ctypes as c
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import live

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "players"))
from launch_window import private_display

APP = None


class Timing(unittest.TestCase):
    def test_epoch(self):
        take = live.actions.Recorder(live.controls(live.DEFAULT))
        origin = 9_000_000_000_000
        for kind, key, delta in [(1,44,-200), (2,44,-100), (1,40,0), (1,40,50), (2,40,90),
                                 (1,44,16_666_667), (1,44,20_000_000), (1,40,100_000_000)]:
            take.event(kind, key, origin+delta)
        self.assertEqual(live.project(take.mapping, take.record())["events"],
                         [dict(tick=1, space=True), dict(tick=6, space=False)])
        take.event(1,44,origin+200_000_000)
        self.assertEqual(len(take.events), 2)
        self.assertEqual(take.tick(origin+16_666_666), 0)

    def test_bounds(self):
        take = live.actions.Recorder(live.controls(live.DEFAULT))
        take.event(1,40,100)
        take.event(2,40,101)
        take.event(1,44,2_000_000_100)
        take.event(1,40,4_000_000_100)
        self.assertEqual(take.events, [])
        self.assertEqual(take.tick(take.stop), 120)
        for kind, code, stamp, error in [(4,0,200,"focus loss"), (2,44,201,"same-tick"),
                                         (2,44,99,"nonmonotonic"), (1,41,201,"cancelled")]:
            sample = live.actions.Recorder(live.controls(live.DEFAULT))
            sample.event(1,40,100)
            sample.event(1,44,200)
            with self.assertRaisesRegex(ValueError, error):
                sample.event(kind, code, stamp)


    def test_missed_focus_and_cancel_at_stop(self):
        messages = [(1,40,100), (2,40,101), (1,40,200)]
        for batch, focused in ((messages, False), (messages + [(4,0,201)], True)):
            with self.assertRaisesRegex(ValueError, "focus"):
                live.drive(live.controls(live.DEFAULT), lambda: (batch, 201, focused), None)

    def test_other_contract(self):
        mapping = live.actions.Map("editor.2", {"select": "ArrowLeft", "drag": "ArrowUp"}, 30, 90)
        take = live.actions.Recorder(mapping)
        for event in [(1,40,0), (2,40,5), (1,80,100), (1,82,200), (1,40,100000000)]:
            take.event(*event)
        events = mapping.validate(take.record())
        self.assertEqual([e["tick"] for e in events], [0, 0, 3, 3])
        for invalid in (dict(schema="other"), dict(rate=True), dict(ticks=4097),
                        dict(events=events*17), dict(events=[dict(events[0], action="secret")])):
            with self.assertRaises(ValueError):
                mapping.validate(dict(take.record(), **invalid))
        for binding in ("KeyA", "Enter", "Escape", "ArrowUp"):
            with self.assertRaises(ValueError):
                live.controls({"mark": binding, "jump": "ArrowUp"})


class Interaction(unittest.TestCase):
    def setUp(self):
        if APP is None:
            self.skipTest("supply a built studio directory")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.result = Path(folder.name) / "live"

    def verify(self, host):
        meta = json.loads((self.result/"live.json").read_bytes())
        self.assertEqual((meta["origin"], meta["transitions"]), (host, 4))
        self.assertTrue(meta["verified_live_buffers"])
        tape = json.loads((self.result/"tape.json").read_bytes())
        first, last = tape["events"]
        data = json.loads((self.result/"actions.json").read_bytes())
        self.assertEqual([e["action"] for e in data["events"]], ["jump","jump","mark","mark"])
        mark = data["events"][2]["tick"]
        self.assertEqual(tape["frames"], [mark])
        for side in ("native", "browser"):
            self.assertTrue((self.result/f"{side}-{mark}.png").is_file())
        for event in data["events"]:
            self.assertEqual(event.keys(), {"tick", "action", "held"})
        self.assertEqual(tape.keys(), {"events", "frames", "format"})
        for row in tape["events"]:
            self.assertEqual(row.keys(), {"space", "tick"})
        self.assertTrue(first["space"] and not last["space"])
        self.assertTrue(0 < first["tick"] < last["tick"] <= meta["stop_tick"])
        self.assertEqual(meta["landing"], first["tick"]+32)
        replay = self.result.parent/"replay"
        result = subprocess.run([sys.executable, HERE/"live.py", APP, replay, "--replay", self.result],
                                capture_output=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["verified_replay"])
        for name in ("motion.bin", "impact.f32", "receipt.json"):
            self.assertEqual((self.result/name).read_bytes(), (replay/name).read_bytes())

        original = (self.result/"actions.json").read_bytes()
        data["events"][0]["tick"] += 1
        (self.result/"actions.json").write_text(json.dumps(data))
        invalid = replay.parent / "invalid"
        proc = subprocess.run([sys.executable, HERE/"live.py", APP, invalid, "--replay", self.result],
                              capture_output=True, timeout=15)
        self.assertIn(b"stale live capture", proc.stderr)
        self.assertFalse(invalid.exists())
        (self.result/"actions.json").write_bytes(original)
        meta["stop_tick"] = 0
        original = (self.result/"live.json").read_bytes()
        (self.result/"live.json").write_text(json.dumps(meta))
        with self.assertRaisesRegex(ValueError, "stop boundary"):
            live.replay(APP, invalid, self.result, live.controls(live.DEFAULT))
        (self.result/"live.json").write_bytes(original)

    def test_browser(self):
        self.interact("browser")

    def test_native(self):
        self.interact("native")

    def test_focus_loss(self):
        self.interact("browser", lose_focus="tab")
        for host in ("native", "browser"):
            with self.subTest(host=host):
                self.interact(host, lose_focus=True)

    def interact(self, host, lose_focus=False):
        with patch.dict(os.environ), private_display() as display:
            flags = ["--bindings", HERE/"arrows.json"] if host == "native" else []
            proc = subprocess.Popen([sys.executable, HERE/"live.py", APP, self.result, "--host", host, *flags])
            x, xt = c.CDLL("libX11.so.6"), c.CDLL("libXtst.so.6")
            x.XOpenDisplay.restype = c.c_void_p
            # Prevent Xlib's default process exit from bypassing display cleanup.
            handler = c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_void_p)(lambda *_: 0)
            x.XSetErrorHandler.restype = c.c_void_p
            previous = x.XSetErrorHandler(handler)
            d = c.c_void_p(x.XOpenDisplay(display.encode()))
            try:
                self.assertTrue(d)
                deadline = time.monotonic()+15
                while time.monotonic() < deadline:
                    listing = subprocess.check_output(["xwininfo", "-root", "-tree"], text=True, timeout=3)
                    found = re.search(r'(0x[0-9a-f]+) "Afterglow \| Enter to record', listing)
                    if found:
                        break
                    self.assertIsNone(proc.poll())
                    time.sleep(.03)
                self.assertTrue(found)
                window = int(found[1], 16)
                root = x.XDefaultRootWindow(d)
                target = x.XCreateSimpleWindow(d, root, 0, 0, 40, 40, 0, 0, 0)
                x.XMapWindow(d, target)
                for focus in (window, target, window):
                    x.XSetInputFocus(d, focus, 2, 0)
                    x.XSync(d, 0)
                    time.sleep(.09)

                def key_event(key, state):
                    code = x.XKeysymToKeycode(d, key)
                    xt.XTestFakeKeyEvent(d, code, state, 0)
                    x.XSync(d, 0)

                key_event(0xff0d, 1)
                key_event(0xff0d, 0)
                deadline = time.monotonic()+6
                while " to jump | " not in subprocess.check_output(
                        ["xwininfo", "-root", "-tree"], text=True, timeout=3):
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.03)
                commands = [(0x71,.02)]
                if not lose_focus:
                    jump, mark = (0xff52, 0xff51) if flags else (0x20, 0xff53)
                    commands.extend([(jump,.11), (mark,.11), (0xff0d,.02)])
                for key, delay in commands:
                    key_event(key, 1)
                    time.sleep(delay)
                    key_event(key, 0)
                    time.sleep(.16)
                if lose_focus:
                    if lose_focus == "tab":
                        # Move keyboard focus from the canvas to the next control.
                        key_event(0xff09, 1)
                        key_event(0xff09, 0)
                    else:
                        x.XSetInputFocus(d, target, 2, 0)
                        x.XSync(d, 0)
                    self.assertEqual(proc.wait(timeout=12), 1)
                    self.assertFalse(self.result.exists())
                    return
                self.assertEqual(proc.wait(timeout=100), 0)
            finally:
                if d:
                    x.XCloseDisplay(d)
                x.XSetErrorHandler(c.c_void_p(previous))
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=5)
        self.verify(host)


if __name__ == "__main__":
    APP = Path(sys.argv.pop(1)).resolve(strict=True)
    unittest.main()
