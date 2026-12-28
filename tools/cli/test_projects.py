"""Exercise the installed command from outside the Bloodsport checkout."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().with_name("bloodsport")


class Workspace(unittest.TestCase):
    def test_programs(self):
        with tempfile.TemporaryDirectory() as temp:
            def call(*args, ok=True):
                p = subprocess.run([CLI, *args], cwd=temp, text=True, capture_output=True)
                self.assertEqual(p.returncode, 0 if ok else 1, p.stderr)
                return p.stdout if ok else p.stderr

            registry = json.loads(call("describe"))
            self.assertIn("mesh", registry["renderers"])
            for name in registry["templates"]:
                folder = Path(temp) / name
                config = json.loads(call("new", name, "--template", name))
                self.assertEqual(config, json.loads(call("describe", "--project", name)))
                call("new", name, "--template", name, ok=False)
                call("check", "--project", name)
                call("test", "--project", name)
                report = json.loads(call("bench", "--project", name, "--repeat", "2"))
                self.assertEqual(len(report["samples_ns"]), 2)
                self.assertGreater(report["median_ns"], 0)
                self.assertEqual(report["name"], config["name"])
                if config["protocol"] == "native":
                    self.assertEqual(call("run", "--project", name), "ticks=2\n")
                    self.assertFalse((folder / "extras/replay").exists())
                else:
                    self.assertTrue((folder / "extras/replay/LICENSE.bloodshot").is_file())
                    call("run", "--project", name, "--record", "record")
                    self.assertIn("verified 3 ticks", call("replay", "record", "--project", name,
                                                          "--from-tick", "1"))
                    self.assertEqual(len(json.loads(call("inspect", "record", "--list"))), 3)
                    config["name"] = "different"
                    (folder / "bloodsport.json").write_text(json.dumps(config))
                    self.assertIn("does not match", call("replay", "record", "--project", name, ok=False))


if __name__ == "__main__":
    unittest.main()
