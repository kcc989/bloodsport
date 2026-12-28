"""Generate original test images in temporary storage and check the offline API."""
import io
import json
from pathlib import Path
from PIL import Image
from cook_texture import cook


def encode(image, kind):
    stream = io.BytesIO()
    image.save(stream, format=kind)
    return stream.getvalue()


image = Image.new("RGBA", (2, 2))
image.putdata([(255, 0, 0, 127), (0, 255, 0, 0), (0, 0, 255, 255), (1, 2, 3, 4)])
png = encode(image, "PNG")
jpeg = encode(Image.new("RGB", (2, 2), "white"), "JPEG")
Path("alpha.png").write_bytes(png)
Path("white.jpg").write_bytes(jpeg)
artifact, manifest = cook(png)
assert artifact[64:] == image.tobytes()
assert (artifact, manifest) == cook(png)
assert cook(jpeg)[0][64:] == bytes([255])*16
stale = json.loads(manifest)
stale["decoder"] += " changed"
Path("stale.json").write_text(json.dumps(stale))

for invalid in (b"", b"not an image", png[:32], jpeg[:-40],
                encode(image, "GIF"), encode(Image.new("L", (8193, 1)), "PNG"),
                encode(Image.new("I;16", (1, 1)), "PNG")):
    try:
        cook(invalid)
    except (ValueError, OSError, SyntaxError):
        continue
    raise AssertionError("Invalid texture was accepted")

# Exercise the standalone CLI, including a corrupt inner header with a
# matching whole-file digest and a decoder change with a current source.
import hashlib
import subprocess
import sys
import cook_texture

previous = Path("previous")
previous.mkdir()
for kind, source in (("png",png),("jpeg",jpeg)):
    expected, canonical = cook(source)
    path = "alpha.png" if kind == "png" else "white.jpg"
    for case in ("hit","decoder","header","oversized"):
        record = bytearray(expected)
        info = json.loads(canonical)
        if case == "decoder":
            info["decoder"] += " old"
        if case == "header":
            record[4] ^= 1
            info["artifact_sha256"] = hashlib.sha256(record).hexdigest()
        body = (json.dumps(info, sort_keys=True, separators=(",", ":"))+"\n").encode()
        (previous / "texture.bmas").write_bytes(record)
        (previous / "manifest.json").write_bytes(body if case != "oversized" else body+b" "*4096)
        destination = Path(f"{kind}-{case}")
        result = subprocess.check_output([sys.executable,cook_texture.__file__,path,destination,
                                          "--reuse",previous],text=True)
        assert ("reused verified texture" in result) == (case == "hit")
        assert (destination / "texture.bmas").read_bytes() == expected
        assert (destination / "manifest.json").read_bytes() == canonical
