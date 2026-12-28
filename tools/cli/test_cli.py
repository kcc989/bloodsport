"""Exercise the actual command and native binaries in a clean working directory."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().with_name("bloodsport")


class Replay(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            def invoke(*args, success=True):
                proc = subprocess.run([CLI, *args], cwd=tmp, text=True, capture_output=True)
                self.assertEqual(proc.returncode == 0, success, proc.stderr)
                return proc.stdout if success else proc.stderr

            path = Path(tmp) / "trace.json"
            source = Path(tmp) / "inputs.json"
            source.write_text("[1, 2, 0]")
            invoke("run", "--example", "custom-world", "--inputs", source, "--record", path)
            self.assertIn("verified 3 ticks", invoke("replay", path))
            row = invoke("inspect", path, "--stream", "grid.cell", "--ticks", "1:1")
            self.assertEqual(json.loads(row), dict(stream="grid.cell", tick=1, value=9))
            trace = json.loads(path.read_text())
            self.assertEqual(trace["ticks"][0]["input_hash"]["lo"], 4105396388567933506)
            trace["inputs"][1] = 1
            path.write_text(json.dumps(trace))
            self.assertIn("input_hash mismatch at tick 1", invoke("replay", path, success=False))
            trace["inputs"][1] = 2
            trace["ticks"][2]["state_hash"]["lo"] ^= 1
            path.write_text(json.dumps(trace))
            self.assertIn("state_hash mismatch at tick 2", invoke("replay", path, success=False))
            source.write_text("[true]")
            self.assertIn("expected", invoke("run", "--example", "platformer", "--inputs",
                                             source, success=False))
            result = json.loads(invoke("run", "--example", "platformer"))
            self.assertEqual(result["sample"]["value"], 7)


if __name__ == "__main__":
    unittest.main()
