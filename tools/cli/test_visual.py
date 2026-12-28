"""Controlled negative raster fixtures for the real comparison command."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from PIL import Image

CLI = Path(__file__).resolve().with_name("bloodsport")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def fixture(root, name, image):
    folder = root / name
    folder.mkdir(exist_ok=True)
    digest = sha(image.tobytes())
    image.save(folder / f"{digest}.png")
    data = dict(format="bloodsport.capture.rgba8.v2", renderer="negative fixture",
                size=image.size, inputs=[0], inputs_sha256=sha(b"[0]"),
                frames=[dict(rgba_sha256=digest)], unique_decoded_frames=1)
    (folder / "manifest.json").write_text(json.dumps(data))


class Visual(unittest.TestCase):
    def test_edges(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = Image.new("RGBA", (64, 64), "black")
            base.paste("white", (32, 0, 64, 64))
            fixture(root, "a", base)

            def compare(image, *args, code=1):
                fixture(root, "b", image)
                proc = subprocess.run([CLI, "compare", "a", "b", *args], cwd=root,
                                      capture_output=True, text=True)
                self.assertEqual(proc.returncode, code, proc.stderr)
                return json.loads(proc.stdout) if proc.stdout else proc.stderr

            edge = ("--edge-tolerance", "5")
            sample = base.copy()
            sample.putpixel((32, 12), (251, 255, 255, 255))
            self.assertEqual(compare(sample)["differences"][0]["first_pixel"], [32, 12])
            result = compare(sample, *edge, code=0)
            self.assertEqual(result["metrics"][0]["accepted_edges"], 1)
            sample.putpixel((32, 12), (255, 255, 255, 251))
            self.assertEqual(compare(sample, *edge)["differences"][0]["accepted_edges"], 0)
            sample.paste((251, 255, 255, 255), (32, 0, 33, 64))
            self.assertEqual(compare(sample, *edge)["differences"][0]["changed_pixels"], 64)
            sample.paste("black", (32, 0, 33, 64))
            self.assertEqual(compare(sample, *edge)["differences"][0]["included_peak"], 255)
            sample = base.copy()
            sample.paste((4, 0, 0, 255), (2, 3, 22, 13))
            report = compare(sample, *edge, "--output", "diagnostics")
            row = report["differences"][0]
            self.assertEqual(row["bounds"], [2, 3, 22, 13])
            self.assertEqual(row["interior_pixels"], 200)
            self.assertEqual(report, json.loads((root / "diagnostics/report.json").read_text()))
            with Image.open(root / "diagnostics/0000.png") as heat:
                self.assertEqual(heat.getpixel((2, 3)), (255, 40, 79))
            mask = Image.new("L", base.size, 255)
            mask.paste(0, (2, 3, 22, 13))
            mask.save(root / "mask.png")
            report = compare(sample, "--mask", "mask.png", code=0)
            self.assertEqual(report["metrics"][0]["masked_changes"], 200)
            self.assertEqual(report["mask_sha256"], sha(mask.tobytes()))
            for value in (0, 127):
                Image.new("L", base.size, value).save(root / "invalid.png")
                self.assertIn("binary", compare(sample, "--mask", "invalid.png"))
            self.assertIn("0..8", compare(sample, "--edge-tolerance", "255"))


if __name__ == "__main__":
    unittest.main()
