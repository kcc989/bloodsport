"""Read the files of recordings. app/record.blood and app/export.blood write them."""
import hashlib
from io import BytesIO
import json


def read(path, limit):
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= limit:
        raise ValueError("expected a bounded local session file")
    return json.loads(path.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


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


def visible_pixels(image):
    from PIL import Image
    clean = Image.new("RGBA", image.size)
    clean.alpha_composite(image)
    return clean
