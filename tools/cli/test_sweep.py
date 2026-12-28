"""Exercise the public sweep entry point with two separately built graphics hosts."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from PIL import Image

import failure_pixels
import sweep

HERE = Path(__file__).resolve().parent
APP = HERE / "object_example"
PLAN = APP / "plan.json"
SUITE = APP / "sweep.json"


def setUpModule():
    failure_pixels.program()  # The player has a time limit, so build its image program first.


class Trials(unittest.TestCase):
    def call(self, *args, fail=False):
        result = subprocess.run([HERE/"bloodsport", *args], cwd=self.root, timeout=180, text=True,
                                capture_output=True)
        self.assertEqual(result.returncode, int(fail), result.stderr)
        return result.stderr if fail else result.stdout

    def test_contract(self):
        plan, suite = (json.loads(p.read_bytes()) for p in (PLAN, SUITE))
        for change in (dict(revision="old"), dict(seeds=[1, True]), dict(steps=7), dict(frames=[3]),
                       dict(metric="host.frame"), dict(candidates=["compact", "left"]),
                       dict(candidates=["medium"]*9), dict(generation=False), dict(secret="never")):
            with self.assertRaises(ValueError):
                sweep.validate(dict(plan, **change), suite)
        rows = [dict(preset=name, value=3) for name in plan["candidates"]]
        self.assertEqual([item["preset"] for item in sweep.rank(plan, rows)], plan["candidates"])
        rows[-1]["value"] = 5
        self.assertEqual(sweep.rank(dict(plan, direction="max"), rows)[0]["preset"], "full")

    def test_external(self):
        tmp = tempfile.TemporaryDirectory(prefix="tuning lab ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.call("new", "app", "--template", "graphics")
        def run(host, out, plan=PLAN, *flags, fail=False):
            return self.call("record", "--adapter", APP/("sweep-"+host), "--suite", SUITE,
                             "--sweep", plan, "--output", out, *flags, fail=fail)
        self.assertIn("allow-tuning", run("native", "bad", fail=True))
        hashes = []
        for host in ("native", "web"):
            self.call("build", "--project", "app", "--target", host, "--output", host+"-build")
            options = ["--private-traces"] if host == "web" else []
            result = json.loads(run(host, host, PLAN, "--allow-tuning", *options))
            self.assertTrue(result["fresh_baseline"])
            self.assertEqual([(r["preset"],r["mean"]) for r in result["ranking"]],
                             [("medium",20), ("full",34), ("compact",38)])
            self.assertEqual(len(result["trials"]), 6)
            self.assertEqual(len(list((self.root/host).glob("*.png"))), 6)
            hashes.append([r["result_sha256"] for r in result["trials"]])
            self.assertNotEqual(hashes[-1][0], hashes[-1][3])
            for row in result["trials"]:
                image, = row["frames"]
                self.assertEqual(image["tick"], 2)
                with Image.open(self.root/host/image["file"]) as png:
                    self.assertEqual(hashlib.sha256(png.tobytes()).hexdigest(), image["rgba_sha256"])
                    self.assertFalse(png.info)
            for private in ("host.frame", "cursor.x", "snapshot", "payload", str(self.root)):
                self.assertNotIn(private, str(result))
        self.assertEqual(*hashes)
        self.assertFalse(list((self.root/"native").glob("*.trace.json")))
        self.assertIn("verified 3 ticks", self.call("replay", "web/01.trace.json", "--adapter",
                      APP/"sweep-native", "--allow-tuning"))
        pin = self.root/"native/receipt.json"
        repeat = json.loads(run("native", "repeat", pin, "--allow-tuning"))
        self.assertEqual(json.loads((self.root/"native/report.json").read_bytes()), repeat)
        self.assertIn("stale sweep", run("web", "bad", pin, "--allow-tuning", fail=True))
        for field, value, message in (("results_sha256", "bad", "invalid sweep receipt"),
                                      ("provenance_sha256", "0"*64, "provenance differs")):
            binding = json.loads(pin.read_bytes())["binding"]
            binding[field] = value
            (self.root/"old").write_text(json.dumps(dict(binding=binding, sha256=sweep.sha(binding))))
            self.assertIn(message, run("native", "bad", "old", "--allow-tuning", fail=True))
        for patch in (dict(revision="v0"), dict(generation=2)):
            stale = dict(json.loads(PLAN.read_bytes()), **patch)
            (self.root/"old").write_text(json.dumps(stale))
            self.assertIn("stale", run("native", "bad", "old", "--allow-tuning", fail=True))
        self.assertFalse((self.root/"bad").exists())


if __name__ == "__main__":
    unittest.main()
