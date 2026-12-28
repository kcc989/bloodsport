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
