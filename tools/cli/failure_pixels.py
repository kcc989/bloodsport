"""A single frame, unmasked exact metrics. Inputs are captured at the reduced assertion."""
import base64
from functools import cache
import hashlib
from io import BytesIO
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FORMAT = "bloodsport.failure-pixels.1"
GFX_NATIVE = ROOT / "backends/gfx-native"
PACKET = ROOT / "scripts/conformance/packet"
BGPU = "bgpu b8861d39cbf95a7ef74e9306b3cf249878486115"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def extent(row):
    w, h = row["width"], row["height"]
    if (any(type(n) is not int or not 1 <= n <= 2048 for n in (w, h)) or w % 64):
        raise ValueError("expected up to 2048x2048 pixels and a width divisible by 64")
    return w, h


def decode(raw, size):
    from PIL import Image
    with Image.open(BytesIO(raw), formats=["PNG"]) as image:
        if image.size != size or image.n_frames != 1:
            raise ValueError("failure canvas dimensions differ")
        return image.convert("RGBA").tobytes()


def save_browser(capture, row, output):
    record = capture.pop("record", None)
    if record is not None:
        if not isinstance(record, list) or len(record) != 64:
            raise ValueError("invalid binding-4 record")
        capture["record_sha256"] = sha(bytes(record))
    data = base64.b64decode(capture.pop("image"), validate=True)
    pixels = decode(data, extent(row))
    if pixels == pixels[:4] * (len(pixels)//4):
        raise ValueError("empty browser readback")
    (output / "browser.png").write_bytes(data)
    return dict(format=FORMAT, rgba_sha256=sha(pixels), png_sha256=sha(data), **capture)


@cache
def program(build=True):
    """The native image program, see app/host_image.blood. Its first build takes a minute or more."""
    options = [] if build else ["--built"]
    result = subprocess.run([HERE / "bloodsport", "--image-program", *options], stdout=subprocess.PIPE, text=True)
    if result.returncode:
        raise ValueError("no native image program")
    return Path(result.stdout.strip())


def render(tmp, folder, record, size, build=True):
    shader = folder / "web/geometry.wgsl.inc"
    exe = program(build)
    output = subprocess.check_output([exe, "triangle", *map(str, size), shader, "failure.rgba"],
                                     input=record, cwd=tmp, timeout=30).decode().splitlines()
    if len(output) != 3 or not output[0].startswith("Adapter ") or not output[1].startswith("Type "):
        raise ValueError("invalid renderer response")
    encode, read = map(int, output[-1].split())
    raw = (tmp / "failure.rgba").read_bytes()
    if len(raw) != 4*size[0]*size[1]:
        raise ValueError("incomplete native readback")
    files = [exe, shader, PACKET/"main.blood", *GFX_NATIVE.glob("*.blood")]
    return raw, dict(renderer=output[0][8:], adapter_type=output[1][5:], wgpu=BGPU,
                     files={p.name:sha(p.read_bytes()) for p in files}, record_sha256=sha(record),
                     phases_ns=dict(encode=encode, submit_and_readback=read), rgba_sha256=sha(raw))


if __name__ == "__main__":
    print(program())
