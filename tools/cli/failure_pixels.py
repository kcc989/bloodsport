"""A single frame, no mask, no pixel tolerance. Inputs are captured at the reduced assertion."""
import base64
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FORMAT = "bloodsport.failure-pixels.1"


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


def render(tmp, folder, record, size):
    home = Path(os.environ.get("WGPU_HOME", ROOT / ".tools/wgpu-v29.0.1.1")).resolve()
    version = (home / "wgpu-native-meta/wgpu-native-git-tag").read_text().strip()
    if version != "v29.0.1.1":
        raise ValueError("expected wgpu-native v29.0.1.1")
    gpu = ROOT / "backends/gfx-wgpu"
    vendor = ROOT / "vendor/bloodshot/src/linux"
    shader = folder / "web/geometry.wgsl.inc"
    lib = home / "lib/libwgpu_native.so"
    exe = tmp / "readback"
    subprocess.run(["clang", "-std=c23", "--embed-dir=" + str(shader.parent),
                    "-I", gpu, "-I", vendor, "-I", home / "include", HERE / "failure.c",
                    lib, "-o", exe], check=True, cwd=tmp)
    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = str(home / "lib") + os.pathsep + env.get("LD_LIBRARY_PATH", "")
    output = subprocess.check_output([exe, *map(str, size)], input=record,
                                     env=env, cwd=tmp, timeout=30).decode().splitlines()
    if len(output) != 3 or not output[0].startswith("Adapter ") or not output[1].startswith("Type "):
        raise ValueError("invalid renderer response")
    encode, read = map(int, output[-1].split())
    raw = (tmp / "failure.rgba").read_bytes()
    if len(raw) != 4*size[0]*size[1]:
        raise ValueError("incomplete native readback")
    files = [exe, lib, shader, gpu/"triangle.h", gpu/"capture.h", vendor/"compute_instance.h", HERE/"failure.c"]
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
    summary = dict(format=FORMAT, size=size, browser=browser, native=native,
                   index=index, tick=capture["tick"], inputs=report["reduced_sha256"],
                   exact=before == after, metrics=metrics,
                   analyze_ns=time.perf_counter_ns()-start)
    (args.pixels / "manifest.json").write_text(json.dumps(summary, indent=2)+"\n")
    return summary
