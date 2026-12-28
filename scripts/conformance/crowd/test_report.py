"""Offline sanity checks for the archived software measurements."""
import copy
import json
from pathlib import Path
import unittest

from run import PROFILES, summarize


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(Path(__file__).with_name("swiftshader.json").read_text())

    def test_summary(self):
        self.assertEqual(summarize(self.data, 60, False), self.data["summary"])
        rows = self.data["samples"]
        for row in rows:
            self.assertAlmostEqual(row["physics_ms"] + row["pose_ms"], row["simulation_ms"])
            self.assertGreaterEqual(row["synchronized_ms"], row["simulation_ms"] + row["encode_submit_ms"])
        self.assertEqual(sum(row["rust_requests"] for row in rows), 642)
        self.assertEqual(sum(row["wasm_growth"] for row in rows), 65536)

    def test_quality_and_mode(self):
        case = self.data
        case.update(PROFILES["preview"], quality="preview", mode="spatial")
        for row in case["samples"]:
            row["solver_calls"] = 152
        summarize(case, 60, False, "preview", "spatial")
        with self.assertRaisesRegex(ValueError, "wrong solver"):
            summarize(case, 60, False, "preview", "scalar")
        case["shadow"] *= 2
        with self.assertRaisesRegex(ValueError, "wrong quality"):
            summarize(case, 60, False, "preview", "spatial")

    def test_backend_and_measurements(self):
        with self.assertRaisesRegex(ValueError, "non-Apple"):
            summarize(self.data, 60, True)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            summarize(self.data, 61, False)
        for field, value in (("color_ms", 0), ("physics_ms", float("nan")),
                             ("bytes", 0), ("solver_calls", 1)):
            bad = copy.deepcopy(self.data)
            for row in bad["samples"]:
                row[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                summarize(bad, 60, False)


if __name__ == "__main__":
    unittest.main()
