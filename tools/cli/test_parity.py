"""End-to-end sampling and diagnostic tests, independent of graphics or Rust."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().with_name("bloodsport")


class Parity(unittest.TestCase):
    def test_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            adapter = root / "program"
            adapter.write_text("""#!/usr/bin/env python3
import json, sys
req = json.load(sys.stdin)
backend = req['backend']
states = [{"position":[0.0, 1.5]}, {"position":[1.0, 2.0]}]
if backend == "float":
    states[1]["position"][0] += 0.125
if backend == "type":
    states[1]["position"][0] = True
print(json.dumps(dict(format=req["format"], inputs_sha256=req["inputs_sha256"],
                      schema="motion.v1", snapshots=states,
                      provenance=dict(backend=backend, adapter="test", driver="CPU", build="fixture"))))
""")
            adapter.chmod(0o700)
            (root / "commands").write_text('[{"key":1},{"key":2}]')

            def run(*args, ok=True):
                proc = subprocess.run([CLI, *args], cwd=root, text=True, capture_output=True)
                self.assertEqual(proc.returncode, 0 if ok else 1, proc.stderr)
                return json.loads(proc.stdout) if proc.stdout else proc.stderr

            for backend in ["base", "float", "type"]:
                run("sample", "--adapter", adapter, "--backend", backend,
                    "--inputs", "commands" if backend == "base" else "base", "--output", backend)
            result = run("diff", "base", "float", ok=False)
            self.assertEqual(result["tick"], 1)
            self.assertEqual(result["difference"]["path"], ["position", 0])
            self.assertTrue(run("diff", "base", "float", "--atol", "0.125")["match"])
            self.assertFalse(run("diff", "base", "type", "--atol", "99", ok=False)["match"])
            self.assertIn("finite", run("diff", "base", "float", "--atol", "nan", ok=False))
            groups = run("summarize", "base", "float", "type")
            self.assertEqual(len(groups), 3)
            data = json.loads((root / "base").read_text())
            data["inputs"][0]["key"] = 9
            (root / "invalid").write_text(json.dumps(data))
            self.assertIn("hash", run("diff", "base", "invalid", ok=False))


if __name__ == "__main__":
    unittest.main()
