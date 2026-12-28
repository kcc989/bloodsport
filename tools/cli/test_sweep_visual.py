"""Detect a color-only Blood change on two independent builds per renderer."""
import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image

from test_sweep import APP, setUpModule
from test_sweep_compare import SweepCLI


class VisualOnly(SweepCLI, unittest.TestCase):
    suite = APP/"timeline-suite.json"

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
                policy = ["--channel-tolerance","1","--edge-tolerance","2"]
                options = ["--attempts","2", *policy]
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
                self.assertIn("settings changed", diagnose("bad", "--attempts", "1", *policy, *verify[-2:], code=1).stderr)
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
