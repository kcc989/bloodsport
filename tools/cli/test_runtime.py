"""External CLI runtime diagnostics. Requires Linux, Blood, wasm-ld and Chromium."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import parity

CLI = Path(__file__).resolve().with_name("bloodsport")


class Runtime(unittest.TestCase):
    def setUp(self):
        stage = tempfile.TemporaryDirectory(prefix="runtime proof ")
        self.addCleanup(stage.cleanup)
        self.root = Path(stage.name)
        self.counter = 0

    def call(self, *args, code="ok", status=0):
        self.counter += 1
        path = self.root / f"d{self.counter}.json"
        p = subprocess.run([CLI, "--diagnostics", path, *args], cwd=self.root, text=True,
                           capture_output=True, timeout=120)
        self.assertEqual(p.returncode, status, p.stderr)
        result = json.loads(path.read_bytes())
        self.assertEqual((result["format"], result["exit"], result["code"]),
                         ("bloodsport.diagnostics.1", status, code), result)
        return result, p.stdout

    def test_host(self):
        _, raw = self.call("new", "app", "--template", "graphics")
        config = json.loads(raw)
        registration = self.root / "app/bloodsport.json"
        config["name"] = "pointer_lab"
        config["audit"]["inputs"] = dict(left=dict(steps=1, move=[110, 150]), right=dict(steps=1, move=[530, 220]))
        config["audit"]["invariants"]["safe_width"] = config["audit"]["invariants"].pop("extent")
        registration.write_text(json.dumps(config))
        shutil.copytree(self.root / "app", self.root / "baseline")
        path = self.root / "app/app/lib.blood"
        original = path.read_text()
        bug = original.replace("* 0.36\n", "* (if x > 400.0 { 0.60 } else { 0.36 })\n")
        self.assertNotEqual(original, bug)
        path.write_text(bug)
        audit = ("audit", "--project", "app")
        result, raw = self.call(*audit, "--seed", "3", "--steps", "4", "--budget", "0", "--output", "scan",
                                status=1, code="invariant_failed")
        self.assertEqual(json.loads(raw)["results"][0]["first_tick"], 2)
        info = result["details"]
        self.assertEqual((info["invariant"], info["streams"], info["tick"]), ("safe_width", ["radius"], 2))
        artifact = Path(info["case"])
        envelope = json.loads(artifact.read_bytes())
        case = envelope["case"]
        self.assertEqual(case["inputs"], ["left", "left", "right"])
        self.assertEqual(set(case), {"contract", "format", "seed", "steps", "indices", "inputs",
                                     "invariant", "result_sha256", "frames"})
        self.assertEqual(len(case["frames"]), 3)
        for private in ('"move"', '"snapshot"', '"x"', '"y"', '"value"', '"content"', str(self.root)):
            self.assertNotIn(private, artifact.read_text())
        replay, recheck = result["recovery"]
        _, raw = self.call(*replay[1:], status=1, code="invariant_failed")
        self.assertTrue(json.loads(raw)["results"][0]["exact_failure"])
        _, raw = self.call(*audit, "--backend", "web", "--replay", artifact, "--output", "web",
                           status=1, code="invariant_failed")
        self.assertTrue(json.loads(raw)["results"][0]["exact_failure"])

        commands = [config["audit"]["inputs"][i] for i in case["inputs"]]
        drive = self.root / "commands.json"
        drive.write_text(json.dumps(commands))
        pair, raw = self.call("diagnose", "baseline", "app", "--inputs", drive, "--select", "radius",
                              "--tolerance", "radius=0.005", "--output", "pair", status=1, code="replay_diverged")
        self.assertEqual(json.loads(raw)["first_divergence"]["tick"], 2)
        self.assertEqual(pair["details"]["streams"], ["radius"])
        drive.write_text("[]")
        again, _ = self.call(*pair["recovery"][0][1:], status=1, code="replay_diverged")
        self.assertEqual(again["details"]["inputs_sha256"], pair["details"]["inputs_sha256"])

        path.write_text(original)
        drift, raw = self.call(*audit, "--backend", "web", "--replay", artifact, "--output", "drift",
                               status=2, code="replay_diverged")
        self.assertEqual(raw, "")
        self.assertFalse((self.root / "drift").exists())
        self.assertEqual((drift["details"]["tick"], drift["details"]["source_index"]), (2, 2))
        self.assertIn("radius", drift["details"]["streams"])
        self.call(*recheck[1:])
        _, raw = self.call(*drift["recovery"][1][1:])
        self.assertEqual(json.loads(raw)["results"][0]["status"], "passed")

        def public(folder):
            trace = json.loads((self.root / folder / "3/candidate/trace.json").read_bytes())
            return {s["stream"]: s["value"] for s in trace["ticks"][2]["streams"]}
        expected, observed = public("web"), public("drift.recheck")
        self.assertEqual(drift["details"]["streams"], sorted(k for k in expected if expected[k] != observed[k]))

        bad = (*audit, "--output", "bad", "--replay")
        legacy = {k: v for k, v in case.items() if k != "frames"}
        (self.root / "legacy").write_text(json.dumps(dict(case=legacy, sha256=parity.sha(legacy))))
        unknown, _ = self.call(*bad, "legacy", status=2, code="replay_diverged")
        self.assertNotIn("tick", unknown["details"])
        case["frames"][1] = "AAAA"
        envelope["sha256"] = parity.sha(case)
        (self.root / "invalid").write_text(json.dumps(envelope))
        self.call(*bad, "invalid", status=2, code="invalid_request")
        config["audit"]["invariants"]["safe_width"]["within"][1] = 210
        registration.write_text(json.dumps(config))
        self.call(*bad, artifact, status=2, code="stale_schema")
        config["diagnosis"]["streams"] = []
        registration.write_text(json.dumps(config))
        self.call(*bad, artifact, status=2, code="invalid_schema")
        self.assertFalse((self.root / "bad").exists())

    def test_stdio(self):
        self.call("new", "queue", "--template", "observable")
        project = ("--project", "queue")
        (self.root / "drive").write_text('[{"advance":0,"delays":[1]},{"advance":2,"delays":[]}]')
        self.call("run", *project, "--inputs", "drive", "--record", "trace")
        path = self.root / "queue/app/main.blood"
        original = path.read_text()
        path.write_text(original.replace("released.push(due)", "released.push(queue.now)"))
        result, raw = self.call("replay", "trace", *project, "--from-tick", "1", status=1, code="replay_diverged")
        self.assertEqual(raw, "")
        self.assertEqual(result["details"]["tick"], 1)
        self.assertEqual(result["details"]["streams"], ["queue.released"])
        path.write_text(original)
        _, raw = self.call(*result["recovery"][0][1:])
        self.assertEqual(raw, "verified 1 ticks starting at 1\n")


if __name__ == "__main__":
    unittest.main()
