"""Reduce and repeat transient and persistent changes across two external build roots."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image

from test_sweep import APP, setUpModule
from test_sweep_compare import SweepCLI


class Reduction(SweepCLI, unittest.TestCase):
    suite = APP/"timeline-suite.json"

    def test_external(self):
        with tempfile.TemporaryDirectory(prefix="paired reduction ") as tmp:
            old, new = Path(tmp)/"old", Path(tmp)/"new"
            plan = json.loads((APP/"timeline.json").read_bytes())
            for self.root in (old, new):
                self.root.mkdir()
                self.cli("new", "app", "--template", "graphics")
                if self.root == new:
                    path = new/"app/app/lib.blood"
                    # Color also changes on the recovery tick where the public values match.
                    changed = path.read_text().replace("* 0.36", "* (if x < 160.0 { 0.54 } else { 0.36 })")
                    path.write_text(changed.replace("1.0, 0.8,", "1.0, 0.7,"))
                    plan["seeds"].reverse()
                for host in ("native", "web"):
                    self.cli("build", "--project", "app", "--target", host, "--output", host+"-build")
                    self.record(host, host, plan)
            for host in ("native", "web"):
                def invoke(name, seed, *options, code=0, roots=(old, new), preset="medium", allow=True):
                    return self.cli("reduce", "--sweeps", old/host, new/host, "--roots", *roots,
                                    "--suite", self.suite, "--adapter", APP/("sweep-"+host),
                                    "--seed", str(seed), "--preset", preset, "--output", name, *options,
                                    *(["--allow-tuning"] if allow else []), code=code)
                self.assertIn("allow-tuning", invoke("bad", 0, allow=False, code=1).stderr)
                self.assertIn("no public", invoke("bad", 0, preset="compact", code=1).stderr)
                self.assertIn("absent", invoke("bad", 0, preset="left", code=1).stderr)
                self.assertIn("attempts", invoke("bad", 0, "--attempts", "9", code=1).stderr)
                pixels = ["--pixels", "--edge-tolerance", "1"]
                self.assertIn("tolerance", invoke("bad", 5, "--edge-tolerance", "1", code=1).stderr)
                for seed in (0, 5):
                    folder = new/(host+str(seed))
                    result = invoke(folder, seed, *pixels)
                    self.assertEqual(result.stdout, (folder/"reduction.json").read_text())
                    row = json.loads(result.stdout)
                    self.assertEqual(row["kept"], [0,1] if seed == 0 else [1])
                    self.assertTrue(row["shortest_verified"])
                    self.assertEqual(row["attempts"], 2)
                    self.assertEqual(row["original"]["first_metric"]["tick"], 2 if seed == 0 else 3)
                    self.assertEqual(row["reduced"]["first_metric"]["tick"], 2)
                    self.assertEqual(row["reduced"]["final"], [22,22] if seed == 0 else [18,72])
                    frames = row["pixels"]["frames"]
                    self.assertEqual([(f["tick"], f["source_tick"]) for f in frames],
                                     [(2, 2), (3, 3)] if seed == 0 else [(2, 3)])
                    self.assertEqual(frames[0]["kind"], "public_and_pixels")
                    self.assertGreater(frames[0]["metrics"]["changed_pixels"], 0)
                    self.assertFalse(frames[0]["within_tolerance"])
                    if seed == 0:
                        self.assertEqual(frames[1]["kind"], "pixels_only")
                    self.assertEqual(len(list(folder.iterdir())), 1 + 3*len(frames))
                    for frame in frames:
                        for role in ("baseline", "candidate", "diff"):
                            ref = frame[role]
                            png = folder/ref["file"]
                            self.assertEqual(hashlib.sha256(png.read_bytes()).hexdigest(), ref["png_sha256"])
                            with Image.open(png) as image:
                                self.assertFalse(image.info)
                                self.assertEqual(hashlib.sha256(image.convert("RGBA").tobytes()).hexdigest(),
                                                 ref["rgba_sha256"])
                    for private in (tmp, "host.frame", "selection.id", "shape.radius", "cursor.x", "payload"):
                        self.assertNotIn(private, result.stdout)
                receipt = folder/"reduction.json"
                fresh = invoke(host+"-repeat", 5, *pixels, "--verify", receipt)
                self.assertEqual(fresh.stdout, result.stdout)
                diff = folder/"02-diff.png"
                saved = diff.read_bytes()
                diff.write_bytes((folder/"02-baseline.png").read_bytes())
                self.assertIn("PNG digest", invoke("bad", 5, *pixels, "--verify", receipt, code=1).stderr)
                diff.write_bytes(saved)
                tampered = new/"tampered.json"
                tampered.write_text(json.dumps(dict(row, kept=[0])))
                self.assertIn("invalid reduction", invoke("bad", 5, "--verify", tampered, code=1).stderr)
                self.assertFalse((new/"bad").exists())
                if host == "native":
                    partial = json.loads(invoke("partial", 5, "--attempts", "1").stdout)
                    self.assertFalse(partial["shortest_verified"])
                    self.assertEqual(partial["kept"], [0,1])
                # Rebuild the candidate after repairing its geometry. The stale
                # receipt must fail even though freshly recorded trials agree.
                path.write_text((old/"app/app/lib.blood").read_text())
                (new/(host+"-build")).rename(new/(host+"-broken"))
                self.cli("build", "--project", "app", "--target", host, "--output", host+"-build")
                self.assertIn("stale build", invoke("bad", 5, *pixels, "--verify", receipt, code=1).stderr)
                self.record(host+"-fixed", host, plan)
                self.assertEqual(self.compare(old/host, new/(host+"-fixed"), code=0)["status"], "equal")


if __name__ == "__main__":
    unittest.main()
