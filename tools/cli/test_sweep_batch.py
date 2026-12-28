"""Batch proofs using separately built native and Chromium graphics applications."""
import json
from pathlib import Path
import tempfile
import unittest

from test_sweep import APP
from test_sweep_compare import SweepCLI
import sweep_batch


class Batch(SweepCLI, unittest.TestCase):
    suite = APP/"timeline-suite.json"

    def test_partial_groups(self):
        def row(seed, public=1, pixel=1):
            return dict(seed=seed, signature=dict(public_sha256=public, pixels=pixel))
        rows = [row(0), row(2), row(3, public=2), row(5, pixel=2)]
        partial = sweep_batch.summarize(rows[:3], [5])
        self.assertEqual(partial["status"], "inconclusive_budget")
        self.assertEqual(partial["provisional_singletons"][0]["seeds"], [3])
        self.assertEqual(partial["unique_failures"], [])
        complete = sweep_batch.summarize(rows, [])
        self.assertEqual(complete["matched_groups"][0]["seeds"], [0,2])
        self.assertEqual(sorted(g["seeds"] for g in complete["unique_failures"]), [[3],[5]])

    def test_hosts(self):
        with tempfile.TemporaryDirectory(prefix="visual batches ") as tmp:
            old, new = Path(tmp)/"old", Path(tmp)/"new"
            def record(host, name):
                self.cli("record", "--suite", self.suite, "--sweep", APP/"batch.json", "--allow-tuning",
                         "--adapter", APP/("visual-"+host), "--output", name)
            for self.root in (old,new):
                self.root.mkdir()
                self.cli("new", "app", "--template", "graphics")
                if self.root == new:
                    path = new/"app/app/lib.blood"
                    path.write_text(path.read_text().replace("1.0, 0.8,", "1.0, (if x < 160.0 { 0.6 } else { 0.8 }),"))
                for host in ("native","web"):
                    self.cli("build", "--project", "app", "--target", host, "--output", host+"-build")
                    record(host, host)
            for host in ("native","web"):
                def run(name, *opts, limit=4, code=0, candidate=host):
                    return self.cli("reduce", "--sweeps", old/host, new/candidate, "--roots", old, new,
                                    "--suite", self.suite, "--adapter", APP/("visual-"+host), "--preset", "medium",
                                    "--allow-tuning", "--batch-limit", str(limit), "--visual-only",
                                    "--output", name, *opts, code=code)
                self.assertIn("1..4", run("bad", limit=5, code=1).stderr)
                self.assertIn("without --attempts", run("bad", "--attempts", "2", code=1).stderr)
                out = new/(host+"-groups")
                result = run(out)
                report = json.loads(result.stdout)
                self.assertEqual(report["status"], "complete")
                self.assertEqual(report["selected"], [0,2,3,5])
                self.assertEqual(report["paired_trials"], 4)
                self.assertEqual(report["matched_groups"][0]["seeds"], [0,2])
                self.assertEqual(report["unique_failures"][0]["seeds"], [5])
                self.assertEqual(report["no_failure"], [3])
                for row in report["records"]:
                    proof = out/row["receipt"]
                    self.assertEqual(json.loads(proof.read_bytes())["sha256"], row["receipt_sha256"])
                    self.assertEqual(len(list(proof.parent.glob("*.png"))), 6)
                self.assertFalse(list(out.rglob("*.trace.json")))
                for key in [tmp,"cursor.x","snapshot","payload","host.frame"]:
                    self.assertNotIn(key, result.stdout)
                verify = ["--verify",out/"batch.json"]
                self.assertEqual(run(host+"-repeat", *verify).stdout, result.stdout)
                self.assertIn("budget", run("bad", *verify, limit=1, code=1).stderr)
                partial = json.loads(run(host+"-partial", limit=1).stdout)
                self.assertEqual(partial["unchecked"], [2,3,5])
                self.assertEqual(partial["status"], "inconclusive_budget")
                self.assertFalse(partial["unique_failures"])
                self.assertEqual(len(list((new/(host+"-partial")).iterdir())), 2)
                pixel = out/"seed-0/02-diff.png"
                saved = pixel.read_bytes()
                pixel.write_bytes((out/"seed-0/02-candidate.png").read_bytes())
                self.assertIn("digest", run("bad", *verify, code=1).stderr)
                pixel.write_bytes(saved)
                path.write_text((old/"app/app/lib.blood").read_text())
                (new/(host+"-build")).rename(new/(host+"-changed"))
                self.cli("build", "--project", "app", "--target", host, "--output", host+"-build")
                self.assertIn("stale build", run("bad", *verify, code=1).stderr)
                record(host, host+"-fixed")
                fixed = json.loads(run(host+"-repair", candidate=host+"-fixed").stdout)
                self.assertEqual(fixed["no_failure"], [0,2,3,5])
                self.assertFalse(fixed["matched_groups"] or fixed["unique_failures"])
                self.assertFalse((new/"bad").exists())


if __name__ == "__main__":
    unittest.main()
