"""Build two external graphics apps and inject one geometry regression."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_sweep import APP, HERE, PLAN, SUITE, setUpModule
from parity import sha


class SweepCLI:
    suite = SUITE

    def cli(self, *args, code=0):
        run = subprocess.run([HERE/"bloodsport", *args], cwd=self.root, text=True,
                             capture_output=True, timeout=240)
        self.assertEqual(run.returncode, code, run.stderr)
        return run

    def record(self, name, host, plan, suite=None):
        Path(self.root, "plan.json").write_text(json.dumps(plan))
        self.cli("record", "--suite", suite or self.suite, "--sweep", "plan.json", "--allow-tuning",
                 "--adapter", APP/("sweep-"+host), "--output", name)

    def compare(self, baseline, candidate, suite=None, code=1, extra=()):
        data = self.cli("compare", baseline, candidate, "--sweeps", self.suite, suite or self.suite, *extra, code=code)
        self.assertNotIn("private-marker", data.stdout)
        self.assertNotIn(str(self.root), data.stdout)
        result = json.loads(data.stdout)
        digest = result.pop("sha256")
        self.assertEqual(digest, sha(result))
        return result


class Comparison(SweepCLI, unittest.TestCase):
    def test_builds(self):
        with tempfile.TemporaryDirectory(prefix="cross build ") as tmp:
            old, new = Path(tmp)/"old", Path(tmp)/"new"
            plan = json.loads(PLAN.read_bytes())
            for self.root in (old, new):
                self.root.mkdir()
                self.cli("new", "app", "--template", "graphics")
                if self.root == new:
                    path = new/"app/app/lib.blood"
                    path.write_text(path.read_text().replace("* 0.36", "* (if x < 160.0 { 0.46 } else { 0.36 })"))
                    plan["seeds"].reverse()
                    plan["candidates"].reverse()
                for host in ("native", "web"):
                    self.cli("build", "--project", "app", "--target", host, "--output", host+"-build")
                    self.record(host, host, plan)
            for host in ("native", "web"):
                out = new/(host+"-comparison")
                result = self.compare(old/host, new/host, extra=("--output", out))
                self.assertEqual(result["status"], "metric_changed")
                self.assertNotEqual(result["baseline"]["provenance_sha256"], result["candidate"]["provenance_sha256"])
                self.assertEqual([result["changed_"+k] for k in ("scores", "observations", "frames")], [3, 3, 3])
                self.assertEqual([r["delta"] for r in result["means"]], [-8, 20, 15])
                self.assertEqual([r["delta"] for r in result["trials"]], [-16, 40, 30, 0, 0, 0])
                saved = json.loads((out/"comparison.json").read_bytes())
                self.assertEqual(saved, dict(result, sha256=sha(result)))
                self.assertEqual(self.compare(old/host, new/host), result)
                self.assertEqual(self.compare(old/host, old/host, code=0)["status"], "equal")
            partial = dict(plan, candidates=["medium", "full"], seeds=[2])
            self.record("partial", "native", partial)
            result = self.compare(old/"native", "partial")
            self.assertEqual(result["coverage"]["candidates"]["missing"], ["compact"])
            self.assertEqual(result["coverage"]["seeds"]["missing"], [3])
            self.assertNotIn("trials", result)
            changed = json.loads(SUITE.read_bytes())
            changed["record_sweep"]["revision"] = "layout.v2"
            suite = new/"registration.json"
            for name in ("revision", "schema"):
                if name == "schema":
                    changed["trace_schema"]["streams"]["layout.error"].update(type="number", note="private-marker")
                suite.write_text(json.dumps(changed))
                self.record(name, "native", dict(partial, revision="layout.v2"), suite)
                result = self.compare("partial", name, suite)
                self.assertEqual(result["status"], "incompatible")
                self.assertIn("registration", result["incompatible"])
                self.assertEqual("metric_schema" in result["incompatible"], name == "schema")
                self.assertNotIn("means", result)
            def reject(reason):
                result = self.cli("compare", "native", "web", "--sweeps", SUITE, SUITE, code=1)
                self.assertIn(reason, result.stderr)
                self.assertFalse(result.stdout)
            (new/"web/00-02.png").write_bytes((new/"web/01-02.png").read_bytes())
            reject("capture")
            report = new/"web/report.json"
            value = json.loads(report.read_bytes())
            value["trials"][0]["value"] = -1
            report.write_text(json.dumps(value))
            reject("evidence")


if __name__ == "__main__":
    unittest.main()
