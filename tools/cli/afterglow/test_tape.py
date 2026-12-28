"""Run with python3 test_tape.py PATH_TO_BUILT_STUDIO."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

APP = None
HERE = Path(__file__).resolve().parent
CLI = HERE.parent / "bloodsport"
HOLD = json.loads((HERE / "hold.json").read_bytes())


class Tapes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def invoke(self, name, tape=None, replay=None, error=None):
        if tape is not None:
            (self.root / "input").write_text(json.dumps(tape))
        args = ["--replay", replay] if replay else ["--tape", "input"]
        p = subprocess.run([sys.executable, HERE / "tape.py", APP or self.root, name, *args],
                           cwd=self.root, capture_output=True, timeout=240)
        if error:
            self.assertEqual(p.returncode, 1)
            self.assertIn(error, p.stderr.decode())
            self.assertFalse((self.root / name).exists())
        else:
            self.assertEqual(p.returncode, 0, p.stderr.decode())
            return json.loads(p.stdout)

    def test_tapes(self):
        if APP is None:
            self.skipTest("supply a built studio directory")
        for label, events, landing in (("held", HOLD["events"], 67), ("silent", [], 0),
                                      ("late", [dict(tick=52, space=True)], 84)):
            original = self.invoke(label, dict(HOLD, events=events))
            self.assertEqual(original["landing"], landing)
            replay = self.invoke(label+"-replay", replay=label)
            self.assertTrue(replay["verified_replay"])
            self.assertEqual(replay["inputs_sha256"], original["inputs_sha256"])
            self.assertEqual((self.root/label/"receipt.json").read_bytes(),
                             (self.root/(label+"-replay")/"receipt.json").read_bytes())
            result = subprocess.check_output([CLI, "diagnose", "--recorded", label+"/record.json",
                label+"-replay/record.json", "--inputs", label+"/inputs.json", "--select", "height",
                "--select", "impact_sha256", "--output", label+"-review"], cwd=self.root)
            self.assertTrue(json.loads(result)["match"])
        blocks = [(self.root/label/"impact.f32").read_bytes() for label in ("silent", "held", "late")]
        self.assertEqual(blocks[0], bytes(38400))
        self.assertEqual(len(set(blocks)), 3)
        twice = [dict(tick=t, space=v) for t, v in [(12, True), (13, False), (52, True), (53, False)]]
        self.invoke("bad", dict(HOLD, events=twice), error="Failed: event")
        receipt = self.root / "held/receipt.json"
        original = json.loads(receipt.read_bytes())
        receipt.write_text(json.dumps(dict(original, build={})))
        self.invoke("bad", replay="held", error="stale replay")
        receipt.write_text(json.dumps(original))
        (self.root/"held/native-51.png").write_bytes(b"corrupt")
        self.invoke("bad", replay="held", error="damaged evidence")

    def test_bad_tapes(self):
        for frames in ([], [True], [120], [1, 1], list(range(9))):
            self.invoke("bad", dict(HOLD, frames=frames), error="capture ticks")
        self.invoke("bad", dict(HOLD, format="afterglow.tape.0"), error="expected afterglow")
        self.invoke("bad", dict(HOLD, events=[{}]*33), error="up to 32")
        for events in ([dict(tick=-1, space=True)], [dict(tick=13, space=1)],
                       [dict(tick=120, space=True)], HOLD["events"]*2, [HOLD["events"][0]]*2):
            self.invoke("bad", dict(HOLD, events=events), error="Space transitions")


if __name__ == "__main__":
    APP = Path(sys.argv.pop(1)).resolve(strict=True)
    unittest.main()
