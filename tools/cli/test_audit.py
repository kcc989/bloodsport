"""External audit regressions. Run web coverage with Playwright, Chromium and wasm-ld."""
import json
from pathlib import Path
import tempfile
import unittest

import debug_audit
import parity


class Suite(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "projects"

    def cli(self, *args, **kwargs):
        return debug_audit.call(self.root, *args, **kwargs)

    def test_queue(self):
        debug_audit.exercise(self.root)
        report = json.loads((self.root / "before/report.json").read_bytes())
        self.assertEqual(report["invariants"]["deadline"], dict(failed_seeds=[2], reference_failed_seeds=[]))
        for path in (self.root / "before").rglob("*"):
            if path.is_file():
                for private in ("queue.released", "queue.interval", "delays", "state_hash", "snapshot"):
                    self.assertNotIn(private, path.read_text())
        base = ("audit", "--project", "candidate", "--output", "bad")
        self.cli(*base, "--seed", "2", "--seed", "2", status=2, error="duplicate seed")
        self.cli(*base, "--steps", "33", status=2, error="invalid suite limits")
        self.cli(*base, "--replay", "before/2/failure.json", status=2, error="did not reproduce")
        case = json.loads((self.root / "before/2/failure.json").read_bytes())
        path = self.root / "tampered.json"
        case["case"]["inputs"][0] = "idle"
        path.write_text(json.dumps(case))
        self.cli(*base, "--replay", path, status=2, error="corrupt failure")
        case["sha256"] = parity.sha(case["case"])
        path.write_text(json.dumps(case))
        self.cli(*base, "--recheck", path, status=2, error="seeded selection")
        path.write_text("x" * 65537)
        self.cli(*base, "--replay", path, status=2, error="bounded failure")
        config = self.root / "candidate/bloodsport.json"
        data = json.loads(config.read_bytes())
        data["trace_schema"]["id"] = "deadline.public.2"
        config.write_text(json.dumps(data))
        self.cli(*base, "--recheck", "before/2/failure.json", status=2, error="stale invariant")
        self.assertFalse((self.root / "bad").exists())

    def test_graphics(self):
        self.root.mkdir()
        self.cli("new", "graphics", "--template", "graphics")
        path = self.root / "graphics/app/lib.blood"
        original = path.read_text()
        path.write_text(original.replace("* 0.36", "* 0.60"))
        cmd = ("audit", "--project", "graphics")
        result = self.cli(*cmd, "--steps", "4", "--seed", "1", "--output", "native", status=1)
        self.assertEqual(result["results"][0]["first"], "extent")
        reference = self.cli(*cmd, "--against", "graphics", "--steps", "4", "--seed", "1",
                             "--output", "both", status=1)
        self.assertEqual(reference["results"][0]["status"], "reference_failed")
        self.assertFalse((self.root / "both/1/failure.json").exists())
        saved = "native/1/failure.json"
        replay = self.cli(*cmd, "--backend", "web", "--replay", saved, "--output", "browser", status=1)
        self.assertTrue(replay["results"][0]["exact_failure"])
        path.write_text(original)
        fixed = self.cli(*cmd, "--backend", "web", "--recheck", saved, "--output", "fixed")
        self.assertEqual(fixed["results"][0]["status"], "passed")


if __name__ == "__main__":
    unittest.main()
