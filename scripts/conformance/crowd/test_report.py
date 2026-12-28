"""Offline sanity checks for the archived software measurements."""
import copy
import json
from pathlib import Path
import unittest

from PIL import Image

from repeat import MODES, combine
from run import PROFILES, changed, noise_limit, summarize
from suite import p95_passes


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(Path(__file__).with_name("swiftshader.json").read_text())

    def test_pass_percentile_uses_paired_frames(self):
        # Each pass has a 7 ms p95, but the peaks happen on different frames.
        rows = [dict(skin_ms=7, shadow_ms=1, color_ms=1),
                dict(skin_ms=1, shadow_ms=7, color_ms=1),
                dict(skin_ms=1, shadow_ms=1, color_ms=7)] * 7
        rows.append(dict(skin_ms=9, shadow_ms=9, color_ms=9))
        self.assertEqual(p95_passes(rows), 9)

    def test_pixel_limits(self):
        left = Image.new("RGBA", (100, 50), (10, 20, 30, 255))
        right = left.copy()
        self.assertEqual(changed(left, right), 0)
        right.putpixel((3, 4), (10, 21, 30, 255))
        right.putpixel((5, 6), (10, 20, 30, 254))
        self.assertEqual(changed(left, right), 2)
        # Software captures stay exact. Apple allows one pixel per thousand.
        self.assertEqual(noise_limit(left, False), 0)
        self.assertEqual(noise_limit(left, True), 5)
        self.assertEqual(noise_limit(left, False, 1/100), 0)
        self.assertEqual(noise_limit(left, True, 1/100), 50)
        with self.assertRaisesRegex(ValueError, "image formats"):
            changed(left, right.convert("RGB"))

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

    def test_selection_receipts(self):
        def read(name):
            return json.loads(Path(__file__).with_name(name).read_text())

        quality, timing = read("palette-error.json"), read("selection.json")
        self.assertEqual(quality["revision"], timing["build"]["revision"])
        self.assertEqual(quality["app"], timing["build"]["sha256"]["app.wasm"])
        self.assertEqual(quality["matching_palettes"], quality["steps"] * 50)
        self.assertEqual(quality["vertices"], 48 * timing["vertices"])
        self.assertLess(quality["radius"], .21 * 4.5)
        self.assertTrue(0 < quality["rms"] <= quality["peak"])
        self.assertEqual((timing["bodies"], timing["quality"], timing["count"]), (200, "reference", 60))
        self.assertEqual(timing["adapter"]["architecture"], "swiftshader")
        for scene in ("all", "compact", "tiered"):
            row = timing[scene]
            n = 200 if scene == "all" else 50
            self.assertEqual(row["totals"]["bytes"], timing["count"] * (176 + n * 41 * 48))
            self.assertEqual(row["summary"]["active"]["max"], n)
            self.assertEqual(row["summary"]["solver_calls"]["max"], 202)
            for key in ("start.png", "end.png"):
                self.assertEqual(row["changed_pixels"][key] > 0, scene == "tiered")

    def test_submission_boundaries(self):
        case = self.data
        case.update(mode="bulk", bodies=200, scene="compact")
        for row in case["samples"]:
            row.update(active=50, solver_calls=202, selection_ms=0, palette_ms=row["pose_ms"])
        summarize(case, 60, False, mode="bulk", scene="compact")
        for field, value, reason in (
            ("active", 200, "submission"), ("selection_ms", 1, "pose time"),
            ("bytes", 393776, "upload"), ("solver_calls", 52, "bridge")
        ):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, reason):
                bad = copy.deepcopy(case)
                bad["samples"][1][field] = value
                summarize(bad, 60, False, mode="bulk", scene="compact")
        with self.assertRaisesRegex(ValueError, "wrong scene"):
            summarize(case, 60, False, mode="bulk", scene="tiered")
        case.update(scene="all")
        for row in case["samples"]:
            row.update(active=200, bytes=393776)
        summarize(case, 60, False, mode="bulk", scene="all")

    def test_bulk(self):
        case = self.data
        case["mode"] = "bulk"
        for row in case["samples"]:
            row["solver_calls"] = 52
        summarize(case, 60, False, mode="bulk")
        case["samples"][5]["solver_calls"] = 51
        with self.assertRaisesRegex(ValueError, "bridge"):
            summarize(case, 60, False, mode="bulk")

    def test_gather_receipt(self):
        def read(name):
            return json.loads(Path(__file__).with_name(name).read_text())

        cpu, browser, single = map(read, ("vectors-linux.json", "vectors-web.json", "gather-reference.json"))
        self.assertEqual(cpu["build"], browser["build"])
        self.assertEqual(single["build"], browser["build"])
        self.assertEqual(single["mode"], "bulk")
        self.assertEqual(single["count"], 60)
        self.assertEqual(single["totals"]["bytes"], single["count"] * 98576)
        for mode, count in zip(MODES, (201, 152, 52, 126), strict=True):
            self.assertEqual(browser[mode]["solver_calls"]["max"], count)
            self.assertEqual(browser[mode]["blood_allocs"]["max"], 0)

    def test_vector_counts(self):
        self.data["mode"] = "vectors"
        for row in self.data["samples"]:
            row["solver_calls"] = 126
        summarize(self.data, 60, False, mode="vectors")
        self.data["samples"][0]["solver_calls"] = 201
        with self.assertRaisesRegex(ValueError, "bridge"):
            summarize(self.data, 60, False, mode="vectors")

    def test_four_modes(self):
        data = json.loads(Path(__file__).with_name("vectors-linux.json").read_text())
        samples = data.pop("runs")
        ranges = data.pop("p95_ranges")
        self.assertEqual(set(ranges), set(MODES))
        self.assertEqual(len(samples), 5)
        self.assertEqual(combine([dict(**data, **s) for s in samples])["p95_ranges"], ranges)
        for sample in samples:
            self.assertEqual(sample["vectors"]["solver_calls"]["max"], 126)

    def test_repeat(self):
        data = json.loads(Path(__file__).with_name("bulk-linux.json").read_text())
        samples = data.pop("runs")
        runs = [dict(**data, **s) for s in samples]
        for r in runs:
            del r["p95_ranges"]
        self.assertEqual(len(runs), 5)
        self.assertEqual(combine(runs, modes=data["p95_ranges"])["p95_ranges"], data["p95_ranges"])
        runs[3]["final_sha256"] = "changed"
        with self.assertRaisesRegex(ValueError, "final state"):
            combine(runs, modes=data["p95_ranges"])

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
