"""Replay committed browser failures outside the checkout. Linux and Blood required."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().with_name("bloodsport")
ARTIFACTS = CLI.parent / "evidence/reproduce"


class Reproduction(unittest.TestCase):
    def run_cli(self, *args, ok=True):
        proc = subprocess.run([CLI, *args], cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0 if ok else 1, proc.stderr)
        return json.loads(proc.stdout) if proc.stdout else proc.stderr

    def create(self, name):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.run_cli("new", name, "--template", name)
        shutil.copytree(ARTIFACTS / name, self.tmp / "case")
        registration = self.tmp / name / "bloodsport.json"
        cfg = json.loads(registration.read_text())
        if name == "graphics":
            cfg["explorer"]["ranges"]["x"] = [0, 400]
        else:
            cfg["explorer"]["ranges"]["radius"] = [12, 200]
        registration.write_text(json.dumps(cfg))
        return ["reproduce", "--project", name, "--bundle", "case", "--output"]

    def test_pointer(self):
        args = self.create("graphics")
        result = self.run_cli(*args, "first")
        self.assertTrue(result["reproduced"])
        self.assertEqual(result["assertion"]["actual"], 500)
        # A native-only change inside the coordinate allowance still fails exact mode.
        app = self.tmp / "graphics/app/lib.blood"
        app.write_text(app.read_text().replace("0.36\n", "0.36001\n"))
        strict = self.run_cli(*args, "strict", ok=False)
        self.assertEqual(strict["difference"]["field"], "radius")
        self.assertTrue(self.run_cli(*args, "bounded", "--atol", ".005")["reproduced"])
        self.assertIn("tolerance", self.run_cli(*args, "bad", "--atol", "10", ok=False))
        (self.tmp / "case/reduced.json").write_text('[{"steps":1}]')
        self.assertIn("digest", self.run_cli(*args, "altered", ok=False))

    def test_launch(self):
        args = self.create("physics")
        result = self.run_cli(*args, "result")
        self.assertTrue(result["reproduced"])
        self.assertEqual(result["assertion"]["index"], 10)
        data = json.loads((self.tmp / "result").read_text())
        self.assertEqual(data["browser"]["rows"], data["native"]["rows"])
        self.assertEqual(data["native"]["rows"][-1]["generation"], 1)


if __name__ == "__main__":
    unittest.main()
