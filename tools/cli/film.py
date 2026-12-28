"""Read recorded frames. app/record.blood measures their delivery."""
import hashlib
from io import BytesIO


def decode(path, digest):
    from PIL import Image

    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= 8 * 1024**2:
        raise ValueError("expected a local PNG up to 8 MiB")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("recorded frame digest mismatch")
    with Image.open(BytesIO(data), formats=["PNG"]) as image:
        if image.width * image.height > 16777216 or image.is_animated:
            raise ValueError("expected a bounded still frame")
        pixels = image.convert("RGBA")
        pixels.info.clear()
        return pixels
