"""Public cross-build comparisons. Requires Linux Blood and Playwright Chromium."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import parity

CLI = Path(__file__).resolve().with_name("bloodsport")


class Pair(unittest.TestCase):
    def setUp(self):
        stage = tempfile.TemporaryDirectory(prefix="paired builds ")
        self.addCleanup(stage.cleanup)
        self.root = Path(stage.name)
        self.index = 0
        self.call("new", "old", "--template", "graphics")
        shutil.copytree(self.root / "old", self.root / "new")
        self.drive = self.root / "drive"
        self.inputs = '["sample0","sample1","sample2"]'
        self.drive.write_text(self.inputs)
        self.base = ("audit", "--runtime", "--against", "old", "--project", "new", "--actions", "drive")
        self.source = self.root / "new/app/lib.blood"
        self.original = self.source.read_text()

    def call(self, *args, code="ok", status=0, env=None):
        self.index += 1
        path = self.root / f"result{self.index}.json"
        run = subprocess.run([CLI, "--diagnostics", path, *args], cwd=self.root, text=True,
                             capture_output=True, timeout=120, env=env)
        self.assertEqual(run.returncode, status, run.stderr[-2048:])
        diag = json.loads(path.read_bytes())
        self.assertEqual(diag["code"], code, diag)
        return json.loads(run.stdout) if run.stdout else None, diag

    def check_host(self, backend):
        self.source.write_text(self.original.replace("* 0.36\n", "* (if x > 400.0 { 0.60 } else { 0.36 })\n"))
        args = (*self.base, "--backend", backend, "--retries", "1")
        failed, diag = self.call(*args, "--output", "broken", code="behavioral_regression", status=1)
        first = failed["first_divergence"]
        self.assertEqual((first["tick"], first["action"]), (2, "sample2"))
        self.assertIn("radius", first["streams"])
        self.assertEqual(failed["results"]["candidate"]["violation_tick"], 2)
        binding = failed["binding"]
        self.assertNotEqual(binding["reference_build"], binding["candidate_build"])
        self.assertNotEqual(binding["reference_source"], binding["candidate_source"])
        for path in (self.root / "broken").iterdir():
            for private in ('"move"', '"snapshot"', str(self.root)):
                self.assertNotIn(private, path.read_text())
        # Recovery reads the archived action names and reference receipt.
        self.drive.write_text("[]")
        self.source.write_text(self.original)
        fixed, _ = self.call(*diag["recovery"][0][1:])
        self.assertEqual(fixed["status"], "matched")
        self.assertIsNone(fixed["first_divergence"])
        self.assertEqual(fixed["binding"]["inputs"], binding["inputs"])
        self.assertEqual(fixed["binding"]["reference_build"], binding["reference_build"])
        self.drive.write_text(self.inputs)

    def test_linux(self):
        self.check_host("native")
        pinned = (*self.base, "--pin", "broken/receipt.json", "--output", "rejected")
        self.drive.write_text('["sample2"]')
        self.call(*pinned, code="stale_receipt", status=2)
        self.drive.write_text(self.inputs)
        # Change the compiler path/version identity without changing the actual backend.
        compiler = Path(shutil.which(os.environ.get("BLOOD_CC", "clang")))
        wrapper = self.root / "compiler"
        wrapper.write_text('#!/bin/sh\nexec "$REAL_CC" "$@"\n')
        wrapper.chmod(0o700)
        self.call(*pinned, code="environment_mismatch", status=2,
                  env=dict(os.environ, REAL_CC=str(compiler), BLOOD_CC=str(wrapper)))
        record = json.loads((self.root / "broken/receipt.json").read_bytes())
        record["receipt"]["reference_build"] = "0" * 64
        tampered = self.root / "corrupt"
        tampered.write_text(json.dumps(record))
        bad = (*self.base, "--output", "rejected", "--pin", tampered)
        self.call(*bad, code="invalid_request", status=2)
        record["sha256"] = parity.sha(record["receipt"])
        tampered.write_text(json.dumps(record))
        self.call(*bad, code="stale_receipt", status=2)
        config = self.root / "new/bloodsport.json"
        data = json.loads(config.read_bytes())
        data["audit"]["invariants"]["extent"]["within"][1] = 500
        config.write_text(json.dumps(data))
        self.call(*pinned, code="schema_changed", status=2)
        self.assertFalse((self.root / "rejected").exists())

    def test_chromium(self):
        self.check_host("web")
        js = self.root / "new/web/controls.js"
        original = js.read_text()
        js.write_text(original.replace("step(command) {",
            "step(command) { const end = performance.now() + 150; while(performance.now() < end) {}"))
        timed, _ = self.call(*self.base, "--backend", "web", "--output", "timing", "--timing-ms", "150",
                             "--pin", "broken/receipt.json", code="performance_only", status=1)
        self.assertEqual(timed["candidate_timing"], "slower")
        self.assertIsNone(timed["first_divergence"])
        self.assertEqual(timed["results"]["candidate"], timed["results"]["reference"])
        times = timed["samples_ns"]
        self.assertGreaterEqual(min(times["candidate"]) - max(times["reference"]), 150000000)

    def test_bounds(self):
        self.source.write_text(self.original.replace("let r =", "while x > 400.0 {}\n    let r ="))
        _, diag = self.call(*self.base, "--timeout-ms", "700", "--output", "slow",
                            code="runtime_timeout", status=2)
        self.assertEqual(diag["details"], {"confirmed": 2, "side": "candidate"})
        self.assertFalse((self.root / "slow").exists())
        self.source.write_text(self.original.replace("* 0.36", "* 0.28"))
        changed, _ = self.call(*self.base, "--output", "intentional", code="behavior_changed", status=1)
        self.assertEqual(changed["first_divergence"]["tick"], 0)
        self.assertEqual(changed["results"]["candidate"]["reason"], "passed")
        self.source.write_text(self.original.replace("let r =", "if x > 400.0 { assert false }\n    let r ="))
        crash, _ = self.call(*self.base, "--output", "crash", code="behavioral_regression", status=1)
        self.assertEqual(crash["first_divergence"], dict(tick=2, action="sample2", missing="candidate"))
        self.assertIn(crash["results"]["candidate"]["reason"], ("application_exit", "application_crash"))


if __name__ == "__main__":
    unittest.main()
