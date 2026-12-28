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
        for key in ("blood_allocs", "buffers", "textures", "wasm_growth"):
            self.assertEqual(sum(row[key] for row in rows), 0)

    def test_quality_and_mode(self):
        case = self.data
        case.update(PROFILES["preview"], quality="preview", mode="bulk")
        summarize(case, 60, False, "preview", "bulk")
        with self.assertRaisesRegex(ValueError, "wrong read mode"):
            summarize(case, 60, False, "preview", "scalar")
        case["shadow"] *= 2
        with self.assertRaisesRegex(ValueError, "wrong quality"):
            summarize(case, 60, False, "preview", "bulk")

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
            for key in ("start.png", "end.png"):
                self.assertEqual(row["changed_pixels"][key] > 0, scene == "tiered")

    def test_submission_boundaries(self):
        case = self.data
        case.update(mode="bulk", bodies=200, scene="compact")
        for row in case["samples"]:
            row.update(active=50, selection_ms=0, palette_ms=row["pose_ms"])
        summarize(case, 60, False, mode="bulk", scene="compact")
        for field, value, reason in (
            ("active", 200, "submission"), ("selection_ms", 1, "pose time"),
            ("bytes", 393776, "upload")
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

    def test_reads(self):
        cpu, browser = [json.loads(Path(__file__).with_name(name).read_text()) for name in ("cpu.json", "reads.json")]
        self.assertEqual(cpu["build"], browser["build"])
        self.assertEqual(self.data["build"], browser["build"])
        self.assertEqual(self.data["state_sha256"], browser["state_sha256"])
        self.assertEqual(self.data["summary"], browser["scalar"])
        for mode in MODES:
            self.assertEqual(browser[mode]["blood_allocs"]["max"], 0)
        self.assertEqual(browser["pixels_from_scalar"], {"bulk": {"start.png": 0, "end.png": 0}})

    def test_repeat(self):
        data = json.loads(Path(__file__).with_name("cpu.json").read_text())
        samples = data.pop("runs")
        ranges = data.pop("p95_ranges")
        self.assertEqual(set(ranges), set(MODES))
        self.assertEqual(len(samples), 5)
        runs = [dict(**data, **s) for s in samples]
        self.assertEqual(combine(runs)["p95_ranges"], ranges)
        runs[3]["final_sha256"] = "changed"
        with self.assertRaisesRegex(ValueError, "final state"):
            combine(runs)

    def test_backend_and_measurements(self):
        with self.assertRaisesRegex(ValueError, "non-Apple"):
            summarize(self.data, 60, True)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            summarize(self.data, 61, False)
        for field, value in (("color_ms", 0), ("physics_ms", float("nan")),
                             ("bytes", 0), ("writes", 1)):
            bad = copy.deepcopy(self.data)
            for row in bad["samples"]:
                row[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                summarize(bad, 60, False)


if __name__ == "__main__":
    unittest.main()
