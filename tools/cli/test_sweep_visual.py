"""Detect a color-only Blood change on two independent builds per renderer."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from PIL import Image

import sweep_pixels
from test_sweep import APP, setUpModule
from test_sweep_compare import SweepCLI


class VisualOnly(SweepCLI, unittest.TestCase):
    suite = APP/"timeline-suite.json"

    def test_renderer(self):
        identity = dict(api="wgpu", adapter="software", runtime="v1")
        for different in (None, {}, dict(identity, adapter="unknown"), dict(identity, runtime="v2")):
            with self.assertRaisesRegex(ValueError, "renderer"):
                sweep_pixels.renderer_pin([dict(renderer=identity), dict(renderer=different)])

    def test_policy(self):
        args = SimpleNamespace(attempts=None, mask=None, channel_tolerance=1, edge_tolerance=0)
        sample = dict(result_sha256="source", frames=[dict(size=[4, 4])])
        with self.assertRaisesRegex(ValueError, "matching observation"):
            sweep_pixels.visual_policy(args, [sample, dict(sample, result_sha256="other")])
        args.edge_tolerance = 1
        with self.assertRaisesRegex(ValueError, "tolerance"):
            sweep_pixels.visual_policy(args, [sample, sample])
        slight = dict(tick=2, metrics=dict(exact_changes=4, changed_pixels=0, masked_changes=0))
        large = dict(tick=3, metrics=dict(exact_changes=6, changed_pixels=2, first_pixel=[0,1]))
        actions = ["setup", "scale", "left", "near"]
        self.assertEqual(sweep_pixels.diagnosis([slight], actions)["status"], "within_tolerance")
        result = sweep_pixels.diagnosis([slight, large], actions)
        self.assertEqual(result["first_exact"]["action"], "left")
        self.assertEqual(result["first_outside_policy"]["action"], "near")

    def test_retained(self):
        source = [dict(timeline=[0,1,2,3])]*2
        row = dict(timeline=[0,1,3], result_sha256="same")
        self.assertTrue(sweep_pixels.retained_observations([row,row], source, [1]))
        self.assertFalse(sweep_pixels.retained_observations([row,row], source, [0]))
        self.assertFalse(sweep_pixels.retained_observations([row,dict(row, result_sha256="drift")], source, [1]))
        self.assertFalse(sweep_pixels.retained_observations([row,dict(row, timeline=[0,1,2])], source, [1]))

    def test_signature(self):
        image = dict(rgba_sha256="aaa", size=[64,64])
        frame = dict(within_tolerance=False, source_tick=3, tick=2,
                     baseline=image, candidate=image, diff=image, metrics=dict(changed_pixels=10))
        def signature(item, renderer="host", policy=1):
            return sweep_pixels.pixel_signature([item], ["setup","preset","near","near"], renderer, policy)
        target = signature(frame)
        self.assertEqual(signature(dict(frame, tick=3)), target)
        self.assertIsNone(signature(dict(frame, within_tolerance=True)))
        self.assertNotEqual(signature(dict(frame, candidate=dict(image, rgba_sha256="bbb"))), target)
        self.assertNotEqual(signature(dict(frame, source_tick=2)), target)
        self.assertNotEqual(signature(frame, renderer="different"), target)
        self.assertNotEqual(signature(frame, policy=2), target)

    def test_external(self):
        with tempfile.TemporaryDirectory(prefix="render change ") as tmp:
            old, new = Path(tmp)/"old", Path(tmp)/"new"
            mask = Path(tmp)/"mask.png"
            image = Image.new("L", (640,400))
            image.paste(255, (400,0,640,400))
            image.save(mask)
            def record(host, name):
                self.cli("record", "--suite", self.suite, "--sweep", APP/"timeline.json", "--allow-tuning",
                         "--adapter", APP/("visual-"+host), "--output", name)
            for self.root in (old, new):
                self.root.mkdir()
                self.cli("new", "app", "--template", "graphics")
                if self.root == new:
                    path = new/"app/app/lib.blood"
                    path.write_text(path.read_text().replace("1.0, 0.8,", "1.0, (if x < 160.0 { 0.6 } else { 0.8 }),"))
                for host in ("native", "web"):
                    self.cli("build", "--project", "app", "--target", host, "--output", host+"-build")
                    record(host, host)
            pins = []
            for host in ("native", "web"):
                def diagnose(name, *opts, code=0, candidate=host):
                    return self.cli("reduce", "--sweeps", old/host, new/candidate, "--roots", old, new,
                                    "--suite", self.suite, "--adapter", APP/("visual-"+host), "--preset", "medium",
                                    "--allow-tuning", "--seed", "5", "--visual-only", "--output", name, *opts, code=code)
                out = new/(host+"-proof")
                result = diagnose(out)
                row = json.loads(result.stdout)
                pins.append(row["renderer_sha256"])
                first = row["diagnosis"]["first_outside_policy"]
                self.assertEqual((first["tick"],first["action"]), (3, "near"))
                self.assertGreater(first["pixels"], 0)
                self.assertIsNone(row["original"]["first_public"])
                self.assertEqual(*row["original"]["results"])
                self.assertNotIn("shortest_verified", row)
                for private in (tmp, "cursor.x", "snapshot", "payload"):
                    self.assertNotIn(private, result.stdout)
                verify = ["--verify", out/"reduction.json"]
                self.assertEqual(diagnose(host+"-again", *verify).stdout, result.stdout)
                self.assertIn("settings changed", diagnose("bad", *verify, "--mask", mask, code=1).stderr)
                masked = new/(host+"-masked")
                filtered = json.loads(diagnose(masked, "--mask", mask, "--channel-tolerance", "1").stdout)
                self.assertEqual(filtered["diagnosis"]["status"], "masked_only")
                self.assertIsNone(filtered["diagnosis"]["first_outside_policy"])
                with Image.open(masked/"03-candidate.png") as png:
                    self.assertEqual(png.getpixel((140,200)), (0,0,0,0))
                self.assertIn("outside the selected policy", diagnose("bad", "--mask", mask,
                              "--attempts", "2", code=1).stderr)
                reduced = new/(host+"-short")
                options = ["--attempts","2","--channel-tolerance","1","--edge-tolerance","2"]
                result = diagnose(reduced, *options)
                short = json.loads(result.stdout)
                self.assertTrue(short["shortest_verified"])
                self.assertEqual(short["kept"], [1])
                self.assertEqual([r["matched"] for r in short["trials"]], [False, True])
                self.assertEqual(short["visual_source"]["diagnosis"]["first_outside_policy"]["tick"], 3)
                self.assertEqual(short["diagnosis"]["first_outside_policy"]["tick"], 2)
                self.assertEqual(short["visual_source"]["pixel_signature"], short["reduced"]["pixel_signature"])
                self.assertTrue(short["reduced"]["public_match"])
                self.assertEqual(*short["reduced"]["results"])
                self.assertEqual(len(list(reduced.glob("*.png"))), 3)
                verify = [*options, "--verify", reduced/"reduction.json"]
                self.assertEqual(diagnose(host+"-short-repeat", *verify).stdout, result.stdout)
                self.assertIn("settings changed", diagnose("bad", *verify, "--mask", mask, code=1).stderr)
                self.assertIn("settings changed", diagnose("bad", *verify, "--attempts", "1", code=1).stderr)
                self.assertFalse((new/"bad").exists())
                path.write_text((old/"app/app/lib.blood").read_text())
                (new/(host+"-build")).rename(new/(host+"-changed"))
                self.cli("build", "--project", "app", "--target", host, "--output", host+"-build")
                self.assertIn("stale build", diagnose("bad", *verify, code=1).stderr)
                record(host, host+"-fixed")
                fixed = json.loads(diagnose(host+"-repair", candidate=host+"-fixed").stdout)
                self.assertEqual(fixed["diagnosis"]["status"], "equal")
                self.assertIn("outside the selected policy", diagnose("bad", *options,
                              candidate=host+"-fixed", code=1).stderr)
            self.assertNotEqual(*pins)


if __name__ == "__main__":
    unittest.main()
