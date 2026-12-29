"""Actual Blood markers in two independent graphics applications."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from phase_example.create import create
import test_runtime_pair

SLOW = """if x > 400.0 {
        let total = x
        for i in 0..90000000 { total = total * 0.999999 + y }
        assert total > x
    }
    """


class AppTiming(unittest.TestCase):
    call = test_runtime_pair.Pair.call

    def exercise(self, backend):
        stage = tempfile.TemporaryDirectory(prefix="registered phases ")
        self.addCleanup(stage.cleanup)
        self.root = Path(stage.name)
        self.index = 0
        create(self.root / "old")
        shutil.copytree(self.root / "old", self.root / "new")
        source = self.root / "new/app/lib.blood"
        original = source.read_text()
        (self.root / "drive").write_text('["sample0","sample1","sample2"]')
        base = ("audit", "--runtime", "--against", "old", "--project", "new", "--actions", "drive",
                "--profile-phases", "--timing-ms", "80", "--backend", backend)
        source.write_text(original.replace("mark(1)", SLOW + "mark(1)"))
        report, diag = self.call(*base, "--output", "slow", code="performance_only", status=1)
        profile = report["profile"]
        self.assertEqual(report["results"]["reference"], report["results"]["candidate"])
        self.assertEqual([(s["phase"], s["tick"]) for s in profile["samples"]
                          if s["status"] == "slower" and s["boundary"] == "subphase"], [("radius", 2)])
        self.assertEqual(len(profile["samples"]), 9)
        for private in ('"marks"', '"move"', str(self.root), "markers.c"):
            self.assertNotIn(private, json.dumps(report))
        source.write_text(original)
        fixed, _ = self.call(*diag["recovery"][0][1:])
        self.assertEqual(fixed["status"], "matched")
        self.assertEqual(fixed["results"], report["results"])
        self.assertTrue(all(s["status"] == "within_margin" for s in fixed["profile"]["samples"]
                            if s["boundary"] == "subphase"))
        source.write_text(original.replace("mark(1)", "mark(2)"))
        _, diag = self.call(*base, "--output", "invalid", code="invalid_phase_stream", status=2)
        self.assertEqual(diag["details"]["tick"], 0)
        self.assertFalse((self.root / "invalid").exists())

    def test_native(self):
        self.exercise("native")

    def test_browser(self):
        self.exercise("web")


if __name__ == "__main__":
    unittest.main()
