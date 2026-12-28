"""Batch proofs using separately built native and Chromium graphics applications."""
import json
from pathlib import Path
import tempfile
import unittest

from test_sweep import APP, setUpModule
from test_sweep_compare import SweepCLI


class Batch(SweepCLI, unittest.TestCase):
    suite = APP/"timeline-suite.json"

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
                self.assertIn("0..40", run("bad", "--group-budget", "41", code=1).stderr)
                options = ["--group-budget", "7"]
                result = run(out, *options)
                report = json.loads(result.stdout)
                self.assertEqual(report["status"], "complete")
                self.assertEqual(report["selected"], [0,2,3,5])
                self.assertEqual(report["paired_trials"], 4)
                self.assertEqual(report["matched_groups"][0]["seeds"], [0,2])
                self.assertEqual(report["unique_failures"][0]["seeds"], [5])
                self.assertEqual(report["no_failure"], [3])
                reductions = report["reductions"]
                self.assertTrue(reductions["search_complete"])
                self.assertEqual(reductions["total_paired_trials"], 11)
                self.assertEqual(reductions["remaining"], 0)
                self.assertEqual([g["representative"] for g in reductions["groups"]], [0,5])
                self.assertEqual([g["paired_trials"] for g in reductions["groups"]], [3,4])
                self.assertEqual([g["kept"] for g in reductions["groups"]], [[0],[1]])
                for group in reductions["groups"]:
                    self.assertEqual(group["state"], "reduced")
                    proof = json.loads((out/group["receipt"]).read_bytes())
                    self.assertEqual(proof["sha256"], group["receipt_sha256"])
                    self.assertTrue(proof["reduced"]["public_match"])
                    self.assertEqual(proof["visual_source"]["pixel_signature"], proof["reduced"]["pixel_signature"])
                for row in report["records"]:
                    proof = out/row["receipt"]
                    self.assertEqual(json.loads(proof.read_bytes())["sha256"], row["receipt_sha256"])
                    self.assertEqual(len(list(proof.parent.glob("*.png"))), 6)
                self.assertFalse(list(out.rglob("*.trace.json")))
                for key in [tmp,"cursor.x","snapshot","payload","host.frame"]:
                    self.assertNotIn(key, result.stdout)
                verify = [*options, "--verify",out/"batch.json"]
                self.assertIn("budget", run("bad", "--group-budget", "6", *verify[-2:], code=1).stderr)
                self.assertEqual(run(host+"-repeat", *verify).stdout, result.stdout)
                self.assertIn("budget", run("bad", *verify, limit=1, code=1).stderr)
                partial = json.loads(run(host+"-partial", "--group-budget", "0", limit=1).stdout)
                self.assertEqual(partial["reductions"]["groups"][0]["state"], "unexamined")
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
                fixed = json.loads(run(host+"-repair", *options, candidate=host+"-fixed").stdout)
                self.assertEqual(fixed["reductions"]["spent"], 0)
                self.assertEqual(fixed["reductions"]["groups"], [])
                self.assertEqual(fixed["no_failure"], [0,2,3,5])
                self.assertFalse(fixed["matched_groups"] or fixed["unique_failures"])
                self.assertFalse((new/"bad").exists())


if __name__ == "__main__":
    unittest.main()
