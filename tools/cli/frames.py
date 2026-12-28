"""Read saved captures. app/captures.blood writes them."""
import hashlib
import json

LEGACY = "bloodsport.draw.rgba8.v1"
FORMAT = "bloodsport.capture.rgba8.v2"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def validate(inputs):
    if not isinstance(inputs, list) or not 1 <= len(inputs) <= 256:
        raise ValueError("expected 1..256 frame inputs")
    return digest(json.dumps(inputs, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())


def dimensions(size):
    if (not isinstance(size, list) or len(size) != 2
            or any(type(n) is not int or not 1 <= n <= 8192 for n in size)
            or size[0] * size[1] > 16777216):
        raise ValueError("invalid RGBA8 dimensions")
    return tuple(size)


def decode(directory, sha, size):
    from PIL import Image

    if not isinstance(sha, str) or len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
        raise ValueError("invalid frame digest")
    with Image.open(directory / f"{sha}.png", formats=["PNG"]) as image:
        if image.size != size or image.mode != "RGBA" or image.n_frames != 1:
            raise ValueError("expected one matching RGBA8 frame")
        raw = image.tobytes()
    if digest(raw) != sha:
        raise ValueError("decoded pixel hash mismatch")
    return raw


def load(directory, raw=None):
    data = json.loads(raw if raw is not None else (directory / "manifest.json").read_bytes())
    dimensions(data["size"])
    if (data["format"] not in (LEGACY, FORMAT)
            or (data["format"] == LEGACY and data["size"] != [640, 400])
            or validate(data["inputs"]) != data["inputs_sha256"]
            or len(data["inputs"]) != len(data["frames"])
            or len({frame["rgba_sha256"] for frame in data["frames"]}) != data["unique_decoded_frames"]):
        raise ValueError("invalid capture metadata")
    return data
