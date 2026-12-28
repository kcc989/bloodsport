"""Verify action-level public comparisons without private replay artifacts."""
import json
from pathlib import Path
import tempfile
import unittest

from test_sweep_compare import SweepCLI
from test_sweep import APP, setUpModule


class Timeline(SweepCLI, unittest.TestCase):
    suite = APP/"timeline-suite.json"

    def test_origins(self):
        with tempfile.TemporaryDirectory(prefix="public timeline ") as tmp:
            old, new = Path(tmp)/"old", Path(tmp)/"new"
            plan = json.loads((APP/"timeline.json").read_bytes())
            for self.root in (old, new):
                self.root.mkdir()
                self.cli("new", "app", "--template", "graphics")
                if self.root == new:
                    path = new/"app/app/lib.blood"
                    path.write_text(path.read_text().replace("* 0.36", "* (if x < 160.0 { 0.54 } else { 0.36 })"))
                    plan["seeds"].reverse()
                    plan["candidates"].reverse()
                for host in ("native", "web"):
                    self.cli("build", "--project", "app", "--target", host, "--output", host+"-build")
                    self.record(host, host, plan)
                    self.assertFalse(list((self.root/host).glob("*.trace.json")))
            for host in ("native", "web"):
                result = self.compare(old/host, new/host)
                self.assertEqual(result["changed_scores"], 1)
                self.assertEqual([r["delta"] for r in result["means"]], [0, 27])
                self.assertEqual(result["baseline"]["timeline"], ["layout.error", "shape.scale"])
                self.assertEqual(result["baseline"]["generation"], 1)
                self.assertNotEqual(result["baseline"]["provenance_sha256"], result["candidate"]["provenance_sha256"])
                for row in result["trials"]:
                    self.assertEqual(row["first_public"], row["first_metric"])
                    event = row["first_metric"]
                    if row["preset"] == "compact":
                        self.assertIsNone(event)
                    else:
                        self.assertEqual(event["action"], "near")
                        self.assertEqual(event["tick"], 2 if row["seed"] == 0 else 3)
                        self.assertEqual(event["changes"], {"layout.error": dict(baseline=18, candidate=72, delta=54)})
                        self.assertEqual(row["delta"], 0 if row["seed"] == 0 else 54)
                        self.assertTrue(any(f["tick"] == event["tick"] and f["changed"] for f in row["frames"]))
                for private in ("cursor.x", "host.frame", "selection.id", "snapshot", "shape.radius"):
                    self.assertNotIn(private, str(result))
                same = self.compare(old/host, old/host, code=0)
                self.assertTrue(all(t["first_public"] is None for t in same["trials"]))
            report = new/"native/report.json"
            altered = json.loads(report.read_bytes())
            altered["trials"][0]["timeline"][1]["layout.error"] += 1
            report.write_text(json.dumps(altered))
            failed = self.cli("compare", old/"native", new/"native", "--sweeps", self.suite, self.suite, code=1)
            self.assertFalse(failed.stdout)
            self.assertIn("altered sweep evidence", failed.stderr)
            receipt = new/"web/receipt.json"
            receipt.rename(new/"archive")
            for missing in (True, False):
                if not missing:
                    receipt.write_text('{"binding":{}}')
                failed = self.cli("compare", old/"web", new/"web", "--sweeps", self.suite, self.suite, code=1)
                self.assertFalse(failed.stdout)
                self.assertIn("invalid sweep receipt", failed.stderr)


if __name__ == "__main__":
    unittest.main()
