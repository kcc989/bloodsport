"""Renderer registration protocol tests. Requires Pillow, no display."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().with_name("bloodsport")


class Renderer(unittest.TestCase):
    def test_sequence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            adapter = root / "adapter"
            adapter.write_text("""#!/usr/bin/env python3
import json, sys
from pathlib import Path
request = json.load(sys.stdin)
for i, command in enumerate(request["inputs"]):
    Path(f"{i:04d}.rgba").write_bytes(bytes(command["color"]) * 6)
print(json.dumps(dict(format=request["format"], inputs_sha256=request["inputs_sha256"],
    size=[3,2], renderer="protocol test", adapter_type="fixture", timing="test values",
    durations_ns=[1] * len(request["inputs"]))))
""")
            adapter.chmod(0o700)

            def run(*args, ok=True):
                proc = subprocess.run([CLI, *args], cwd=root, text=True, capture_output=True)
                self.assertEqual(proc.returncode, 0 if ok else 1, proc.stderr)
                return json.loads(proc.stdout) if ok else proc.stderr

            (root / "colors").write_text('[{"color":[1,2,3,4]},{"color":[1,2,3,4]}]')
            capture = ["capture", "--renderer", adapter, "--output"]
            self.assertIn("unique decoded", run(*capture, "failed", "--inputs", "colors",
                                                "--min-unique", "2", ok=False))
            self.assertFalse((root / "failed").exists())
            data = run(*capture, "one", "--inputs", "colors")
            self.assertEqual(data["unique_decoded_frames"], 1)
            run(*capture, "two", "--inputs", "one/manifest.json")
            self.assertEqual(run("compare", "one", "two")["differences"], [])
            data["inputs"][0]["color"][0] = 5
            (root / "modified").write_text(json.dumps(data))
            self.assertIn("input hash mismatch", run(*capture, "bad", "--inputs", "modified", ok=False))
            (root / "colors").write_text('[{"color":[1,2,3]}]')
            self.assertIn("invalid readback", run(*capture, "short", "--inputs", "colors", ok=False))


if __name__ == "__main__":
    unittest.main()
