"""Drive trusted Night Rail on two private displays. Supply PROJECT NEW_DIRECTORY."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest

from console import MAP, project, check_capture
from recording.window_test import exercise

HERE = Path(__file__).resolve().parent


class Panel(unittest.TestCase):
    def test_bounds(self):
        events = [dict(tick=i, action="mark", held=i%2 == 0) for i in range(13)]
        with self.assertRaisesRegex(ValueError,"six marks"):
            project(MAP.record(events))
        with self.assertRaisesRegex(ValueError,"invalid action"):
            project(MAP.record([dict(tick=40, action="clear", held=True)]))

    def test_windows(self):
        for host in ("browser", "native"):
            dest = ROOT / host
            command = [sys.executable, HERE/"console.py", APP, dest, "--host", host, "--observe"]
            # Clear the signal across block five, brake, mark a frame.
            args = (self, command, dest, "Night Rail", "Up to clear",
                    [(0xff52,.70), (0xff54,.32), (0x20,.25)])
            exercise(*args, lose_focus=True)
            exercise(*args)
            record = json.loads((dest/"actions.json").read_bytes())
            self.assertEqual([e["action"] for e in MAP.validate(record)],
                             ["clear","clear","brake","brake","mark","mark"])
            self.assertNotIn("Arrow", json.dumps(record))
            inputs = json.loads((dest/"inputs.json").read_bytes())
            self.assertTrue(any(i["green"] for i in inputs))
            self.assertTrue(any(i["elapsed_ms"] == 0 for i in inputs))
            mark = record["events"][4]["tick"]
            self.assertTrue((dest/f"{mark}.png").is_file())
            ticks = json.loads((dest/"trace.json").read_bytes())["ticks"]
            blocks = [e["value"] for t in ticks for e in t["streams"] if e["stream"] == "train.block"]
            self.assertIn(6, blocks)
            for name, bad in [(f"{mark}.png", b"corrupt"),
                              ("actions.json",json.dumps(dict(record,schema="old")).encode()),
                              ("receipt.json",b'{"format":"old"}')]:
                path = dest/name
                original = path.read_bytes()
                try:
                    path.write_bytes(bad)
                    with self.assertRaises(ValueError):
                        check_capture(dest)
                finally:
                    path.write_bytes(original)
            path = dest/"observations.json"
            report = json.loads(path.read_bytes())
            self.assertEqual(report["schema"],"rail.live.1")
            self.assertGreater(len(report["rows"]),6)
            self.assertEqual([row["values"]["train.block"] for row in report["rows"]],
                             blocks[:len(report["rows"])])
            self.assertEqual([row["end_ns"] for row in report["rows"]],
                             [(i+1)*100000000 for i in range(len(report["rows"]))])
            self.assertGreater(len(set(row["rgb_sha256"] for row in report["rows"])),3)
            original = path.read_bytes()
            try:
                path.write_bytes(b"{}")
                with self.assertRaisesRegex(ValueError,"corrupt capture"):
                    check_capture(dest)
            finally:
                path.write_bytes(original)
            # A matching file digest alone must never count as verified replay.
            receipt = dest/"receipt.json"
            baseline = receipt.read_bytes()
            bad = ROOT/(host+"-bad")
            try:
                if host == "native":
                    report["rows"][2]["rgb_sha256"] = "0"*64
                    message = b"frame mismatch at tick 2"
                else:
                    report["rows"][2]["values"]["signal.waits"] += 1
                    message = b"observation mismatch at tick 2: signal.waits"
                path.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
                changed = json.loads(baseline)
                changed["files"][path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
                receipt.write_text(json.dumps(changed))
                failed = subprocess.run([sys.executable,HERE/"console.py",APP,bad,"--replay",dest],
                                        capture_output=True,timeout=120)
                self.assertEqual(failed.returncode,1)
                self.assertIn(message,failed.stderr)
                self.assertFalse(bad.exists())
            finally:
                path.write_bytes(original)
                receipt.write_bytes(baseline)
            again = ROOT / (host+"-repeat")
            result = subprocess.check_output([sys.executable, HERE/"console.py", APP, again,
                                              "--replay", dest], timeout=120)
            self.assertTrue(json.loads(result)["verified_replay"])
            self.assertEqual(original,(again/"observations.json").read_bytes())
            self.assertEqual((dest/"receipt.json").read_bytes(),(again/"receipt.json").read_bytes())


if __name__ == "__main__":
    APP = Path(sys.argv.pop(1)).resolve(strict=True)
    ROOT = Path(sys.argv.pop(1)).resolve()
    ROOT.mkdir()
    unittest.main()
