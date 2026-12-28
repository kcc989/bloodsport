"""Black-box diagnosis for app-owned public records without a compiler."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().with_name("bloodsport")


class Recorded(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.item = dict(format="bloodsport.observations.1", inputs=[False, True],
            trace_schema=dict(id="example.v1", streams={
                "x": dict(kind="event", type="number", per_tick=True),
                "other": dict(kind="event", type="string", per_tick=True)}),
            rows=[dict(x=n, other="only-local") for n in (0, 2**53)])
        (self.root / "left").write_text(json.dumps(self.item))
        (self.root / "inputs").write_text(json.dumps(self.item["inputs"]))

    def call(self, folder, *args, status=1):
        (self.root / "right").write_text(json.dumps(self.item))
        result = subprocess.run([CLI, "--diagnostics", folder+".json", "diagnose", "--recorded",
            "left", "right", "--select", "x", "--inputs", "inputs", "--output", folder, *args],
            cwd=self.root, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stdout

    def test_public(self):
        self.item["rows"][0]["other"] = "irrelevant"
        self.assertTrue(json.loads(self.call("same", status=0))["match"])
        self.item["rows"][1]["x"] += 1
        result = json.loads(self.call("change"))
        self.assertEqual(result["first_divergence"]["tick"], 1)
        self.assertIsNone(result["resume_from"])
        for file in (self.root/"change").iterdir():
            self.assertNotIn(b"only-local", file.read_bytes())
            self.assertNotIn(b"irrelevant", file.read_bytes())
        command = json.loads((self.root/"change.json").read_bytes())["recovery"][0]
        self.assertIn("--recorded", command)
        self.assertEqual(json.loads(subprocess.run(command, capture_output=True, timeout=10).stdout), result)

    def test_invalid(self):
        self.call("pixels", "--pixels")
        self.call("hidden", "--select", "missing")
        self.item["inputs"][0] = 0
        self.call("wrong-input")
        self.item["inputs"][0] = False
        self.item["trace_schema"]["id"] = "stale"
        self.call("stale")
        self.item["trace_schema"]["id"] = "example.v1"
        self.item["rows"][0]["x"] = True
        self.call("wrong-type")
        self.item["rows"].pop()
        self.call("short")
        self.assertFalse(any(p.is_dir() for p in self.root.iterdir()))


if __name__ == "__main__":
    unittest.main()
