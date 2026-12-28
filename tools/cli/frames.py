"""Capture draw's real native RGBA8 readbacks and compare decoded pixels."""
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

SIZE = (640, 400)
FORMAT = "bloodsport.draw.rgba8.v1"
DEFAULT = [[320, 200], [160, 200]]
DRAW = Path(__file__).resolve().parents[2] / "target/draw"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def validate(inputs):
    if (type(inputs) is not list or not 1 <= len(inputs) <= 256 or any(
            type(p) is not list or len(p) != 2 or any(
                type(v) is not int or not 0 <= v < limit for v, limit in zip(p, SIZE))
            for p in inputs)):
        raise ValueError("expected 1..256 [x,y] integer pairs inside 640x400")
    return digest(json.dumps(inputs, separators=(",", ":")).encode())


def decode(directory, sha):
    from PIL import Image

    if not isinstance(sha, str) or len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
        raise ValueError("invalid frame digest")
    with Image.open(directory / f"{sha}.png", formats=["PNG"]) as image:
        if image.size != SIZE or image.mode != "RGBA" or image.n_frames != 1:
            raise ValueError("expected one 640x400 RGBA8 frame")
        raw = image.tobytes()
    if digest(raw) != sha:
        raise ValueError("decoded pixel hash mismatch")
    return raw


def capture(output, source):
    from PIL import Image

    inputs = json.loads(source.read_text()) if source else DEFAULT
    if isinstance(inputs, dict) and inputs.get("format") == FORMAT:
        if validate(inputs["inputs"]) != inputs["inputs_sha256"]:
            raise ValueError("input hash mismatch")
        inputs = inputs["inputs"]
    input_hash = validate(inputs)
    if output.exists():
        raise ValueError("capture output must be a new directory")
    if not (DRAW / "capture").is_file():
        raise ValueError("build examples/draw/build.sh with WGPU_HOME first")
    env = os.environ.copy()
    libs = [str(DRAW)]
    if env.get("WGPU_HOME"):
        libs.append(str(Path(env["WGPU_HOME"]).resolve() / "lib"))
    if env.get("LD_LIBRARY_PATH"):
        libs.append(env["LD_LIBRARY_PATH"])
    env["LD_LIBRARY_PATH"] = os.pathsep.join(libs)
    payload = str(len(inputs)) + "\n" + "".join(f"{x} {y}\n" for x, y in inputs)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        tmp = Path(work)
        lines = subprocess.check_output([DRAW / "capture", "--stream"], env=env,
                                        cwd=tmp, input=payload, text=True).splitlines()
        if (len(lines) != len(inputs) + 2 or not lines[0].startswith("Adapter ")
                or not lines[1].startswith("Type ")):
            raise ValueError("unexpected capture response, rebuild examples/draw")
        folder = tmp / "capture"
        folder.mkdir()
        frames = []
        seen = set()
        for i, (x, y) in enumerate(inputs):
            row = lines[i+2].split()
            if len(row) != 5 or row[:4] != ["Frame", str(i), str(x), str(y)] or int(row[4]) <= 0:
                raise ValueError(f"invalid readback timing or input at frame {i}")
            raw = (tmp / f"{i:04d}.rgba").read_bytes()
            if len(raw) != SIZE[0] * SIZE[1] * 4:
                raise ValueError("incomplete readback")
            sha = digest(raw)
            if sha not in seen:
                Image.frombytes("RGBA", SIZE, raw).save(folder / f"{sha}.png")
                if raw != decode(folder, sha):
                    raise ValueError("lossless encoding failed")
                seen.add(sha)
            frames.append(dict(rgba_sha256=sha, draw_through_readback_ns=int(row[4])))
        manifest = dict(format=FORMAT, size=list(SIZE), renderer=lines[0][8:],
                        adapter_type=lines[1][5:], inputs=inputs, inputs_sha256=input_hash,
                        frames=frames, unique_decoded_frames=len(seen))
        (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        folder.rename(output)
        print(json.dumps(manifest))


def load(directory):
    data = json.loads((directory / "manifest.json").read_text())
    if (data["format"] != FORMAT or data["size"] != list(SIZE)
            or validate(data["inputs"]) != data["inputs_sha256"]
            or len(data["inputs"]) != len(data["frames"])
            or len({frame["rgba_sha256"] for frame in data["frames"]}) != data["unique_decoded_frames"]):
        raise ValueError("invalid capture metadata")
    return data


def compare(left, right):
    a, b = load(left), load(right)
    if a["inputs"] != b["inputs"]:
        raise ValueError("input sequences differ, rerun capture with --inputs baseline/manifest.json")
    changes = []
    for i, (x, y) in enumerate(zip(a["frames"], b["frames"], strict=True)):
        before = decode(left, x["rgba_sha256"])
        after = decode(right, y["rgba_sha256"])
        if before != after:
            count = sum(p != q for p, q in zip(memoryview(before).cast("I"), memoryview(after).cast("I")))
            changes.append(dict(frame=i, changed_pixels=count))
    print(json.dumps(dict(frames=len(a["frames"]), differences=changes)))
    return int(bool(changes))
