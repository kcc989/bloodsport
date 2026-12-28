"""A single frame, unmasked exact metrics. Inputs are captured at the reduced assertion."""
import base64
from contextlib import contextmanager
import fcntl
from functools import cache
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FORMAT = "bloodsport.failure-pixels.1"
GFX_NATIVE = ROOT / "backends/gfx-native"
PACKET = ROOT / "scripts/conformance/packet"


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


def bgpu():
    home = Path(os.environ.get("WGPU_HOME", ROOT / ".tools/bgpu-v0.1.4")).resolve()
    version = "bgpu " + (home / "bgpu-revision").read_text().strip()
    if version != "bgpu b8861d39cbf95a7ef74e9306b3cf249878486115":
        raise ValueError("expected bgpu v0.1.4 from scripts/bgpu.sh")
    return home, version


@contextmanager
def locked(path):
    with path.open("w") as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        yield


@cache
def program(build=True):
    """The native image program. Its first build takes a minute or more, later calls use it again."""
    home, version = bgpu()
    blood = Path(shutil.which(os.environ.get("BLOOD", "blood")) or "blood").resolve(strict=True)
    folders = [GFX_NATIVE, ROOT / "packages/gfx", PACKET, home / "packages"]
    inputs = [blood] + sorted(p for folder in folders for p in folder.rglob("*") if p.is_file())
    key = sha("".join(f"{p} {sha(p.read_bytes())}\n" for p in inputs).encode())
    folder = ROOT / "target/packet"
    exe = folder / key / "readback"
    if exe.is_file():
        return exe
    if not build:
        raise ValueError(f"first build the native image program: python3 {Path(__file__).resolve()}")
    folder.mkdir(parents=True, exist_ok=True)
    with locked(folder / "lock"):
        if not exe.is_file():
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                subprocess.run(["bash", GFX_NATIVE / "build.sh", Path(tmp) / "readback", "packet.main",
                                ROOT / "packages/gfx", PACKET],
                               check=True, env=dict(os.environ, WGPU_HOME=str(home)))
                exe.parent.mkdir(exist_ok=True)
                os.replace(Path(tmp) / "readback", exe)
    return exe


def render(tmp, folder, record, size, build=True):
    version = bgpu()[1]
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
    return raw, dict(renderer=output[0][8:], adapter_type=output[1][5:], wgpu=version,
                     files={p.name:sha(p.read_bytes()) for p in files}, record_sha256=sha(record),
                     phases_ns=dict(encode=encode, submit_and_readback=read), rgba_sha256=sha(raw))


def compare(args, folder, tmp, report, expected, result):
    from PIL import Image
    import visual
    capture = report["capture"]
    index = expected["index"]
    row = result["browser"]["rows"][index]
    size = extent(row)
    raw = (args.bundle / "browser.png").read_bytes()
    if (capture["format"] != FORMAT or sha(raw) != capture["png_sha256"]
            or capture["index"] != index or capture["tick"] != row[report["contract"]["tick"]]
            or capture["proof"] != report["proof_sha256"]):
        raise ValueError("browser capture does not match failure")
    before = decode(raw, size)
    if sha(before) != capture["rgba_sha256"]:
        raise ValueError("decoded browser hash mismatch")
    record = (tmp / "failure.bin").read_bytes()
    if len(record) != 64:
        raise ValueError("missing native triangle")
    after, native = render(tmp, folder, record, size)
    native.update(build=result["native"]["build"], driver=result["native"]["driver"],
                  tick=result["native"]["rows"][index][report["contract"]["tick"]])
    args.pixels.mkdir(parents=True)
    (args.pixels / "browser.png").write_bytes(raw)
    Image.frombytes("RGBA", size, after).save(args.pixels / "native.png")
    start = time.perf_counter_ns()
    metrics = visual.analyze(before, after, visual.coverage(None, size), 0, 0, args.pixels / "diff.png")
    browser = dict(capture, version=report["browser"], renderer=result["browser"]["renderer"],
                   files=report["files"])
    policy = raster_policy(args.raster_mode, metrics, capture.get("record_sha256"),
                           native["record_sha256"], before, after)
    summary = dict(format=FORMAT, size=size, browser=browser, native=native, **policy,
                   index=index, tick=capture["tick"], inputs=report["reduced_sha256"],
                   metrics=metrics,
                   analyze_ns=time.perf_counter_ns()-start)
    (args.pixels / "manifest.json").write_text(json.dumps(summary, indent=2)+"\n")
    return summary


def raster_policy(mode, metrics, browser_record, native_record, before, after):
    exact = before == after
    budget = metrics["included_pixels"] // 4000 if mode == "bounded" else 0
    accepted = exact or (mode == "bounded" and browser_record is not None
                         and browser_record == native_record and before[3::4] == after[3::4]
                         and metrics["max_channel_delta"] <= 1
                         and metrics["exact_changes"] <= budget)
    return dict(mode=mode, exact=exact, accepted=accepted, pixel_budget=budget)


if __name__ == "__main__":
    print(program())
