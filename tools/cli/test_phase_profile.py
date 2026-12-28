"""Cross-build CPU elapsed-time exercise on the generated external app."""
import json
import unittest

import runtime_pair
import test_runtime_pair


class Profile(unittest.TestCase):
    call = test_runtime_pair.Pair.call

    def setUp(self):
        test_runtime_pair.Pair.setUp(self)
        for tree in ("old", "new"):
            path = self.root / tree / "bloodsport.json"
            config = json.loads(path.read_bytes())
            config["audit"]["phases"] = {"input": "pointer", "step": "geometry"}
            path.write_text(json.dumps(config))
        self.base += ("--profile-phases", "--timing-ms", "60")

    def exercise(self, backend):
        slow = """if x > 400.0 {
        let total = x
        for i in 0..60000000 { total = total * 0.999999 + y }
        assert total > x
    }
    """
        self.source.write_text(self.original.replace("let r =", slow + "let r ="))
        report, diag = self.call(*self.base, "--backend", backend, "--output", "slow",
                                 code="performance_only", status=1)
        self.assertEqual(report["results"]["candidate"], report["results"]["reference"])
        profile = report["profile"]
        self.assertFalse(profile["gpu_timer"])
        self.assertEqual((profile["warmup_pairs"], profile["measured_pairs"]), (1, 3))
        self.assertEqual([(r["phase"], r["tick"]) for r in profile["samples"]
                          if r["status"] == "slower"], [("geometry", 2)])
        self.assertEqual(len(profile["samples"]), 6)
        for row in profile["samples"]:
            self.assertEqual(len(row["candidate_ns"]), 3)
        for private in ('"move"', '"snapshot"', str(self.root)):
            self.assertNotIn(private, json.dumps(report))
        self.source.write_text(self.original)
        fixed, _ = self.call(*diag["recovery"][0][1:])
        self.assertEqual(fixed["status"], "matched")
        self.assertEqual(fixed["binding"]["inputs"], report["binding"]["inputs"])
        self.assertEqual(fixed["results"], report["results"])
        if backend == "native":
            receipt = json.loads((self.root / "slow/receipt.json").read_bytes())
            self.call(*self.base, "--pin", "slow/receipt.json", "--retries", "3",
                      "--output", "wrong-count", code="stale_receipt", status=2)
            host = dict(report["environment"], cpu_sha256="0" * 64)
            host.pop("browser")
            receipt["receipt"]["toolchain"] = runtime_pair.parity.sha(host)
            receipt["sha256"] = runtime_pair.parity.sha(receipt["receipt"])
            (self.root / "other-host.json").write_text(json.dumps(receipt))
            self.call(*self.base, "--pin", "other-host.json", "--output", "wrong-host",
                      code="environment_mismatch", status=2)

    def test_native_phase(self):
        self.exercise("native")

    def test_web_phase(self):
        self.exercise("web")

    def test_registration(self):
        path = self.root / "new/bloodsport.json"
        config = json.loads(path.read_bytes())
        for labels in ({"input": "x", "step": "x"}, {"gpu": "x"}, {"input": "../private"}):
            config["audit"]["phases"] = labels
            with self.assertRaises(ValueError):
                runtime_pair.audit.contract(config)
        config["audit"]["phases"] = {"step": "different"}
        path.write_text(json.dumps(config))
        self.call(*self.base, "--output", "reject", code="schema_changed", status=2)

    def test_noise(self):
        def rows(ns):
            return [[dict(index=0, input_ns=x*1000000)] for x in ns]
        report = runtime_pair.phase_report({"input": "dispatch"}, ["sample"],
                [rows([1, 2, 3]), rows([300, 1, 180])], 60, "native", 3000)
        self.assertEqual(report["samples"][0]["status"], "inconclusive")
        self.assertEqual(report["status"], "inconclusive")
        with self.assertRaises(ValueError):
            runtime_pair.phase_report({"input": "dispatch"}, ["sample"],
                    [rows([1, 2, 3]), rows([1, 2, -1])], 60, "native", 3000)


if __name__ == "__main__":
    unittest.main()
