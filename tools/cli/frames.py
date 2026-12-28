"""Capture application RGBA8 readbacks and compare decoded pixels."""
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

import native_draw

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


def capture(output, source, renderer=None, minimum=1, backend=None):
    from PIL import Image

    if backend and not renderer:
        raise ValueError("select a renderer for --backend")
    if renderer and not source:
        raise ValueError("registered renderer requires --inputs")
    inputs = json.loads(source.read_text()) if source else native_draw.DEFAULT
    if isinstance(inputs, dict) and inputs.get("format") in (LEGACY, FORMAT):
        if validate(inputs["inputs"]) != inputs["inputs_sha256"]:
            raise ValueError("input hash mismatch")
        inputs = inputs["inputs"]
    input_hash = validate(inputs)
    if output.exists():
        raise ValueError("capture output must be a new directory")
    if not 1 <= minimum <= len(inputs):
        raise ValueError("invalid minimum unique frame count")
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        tmp = Path(work)
        if renderer:
            program = renderer.resolve(strict=True)
            request = dict(format=FORMAT, inputs=inputs, inputs_sha256=input_hash)
            if backend:
                request["backend"] = backend
            response = json.loads(subprocess.check_output(
                [program], input=json.dumps(request, sort_keys=True).encode(), cwd=tmp))
            if response["format"] != FORMAT or response["inputs_sha256"] != input_hash:
                raise ValueError("renderer response does not match input sequence")
        else:
            response = native_draw.render(tmp, inputs)
        size = dimensions(response["size"])
        for key in ("renderer", "adapter_type", "timing"):
            if not isinstance(response[key], str) or not response[key].strip():
                raise ValueError(f"missing renderer metadata: {key}")
        times = response["durations_ns"]
        if (not isinstance(times, list) or len(times) != len(inputs)
                or any(type(n) is not int or n <= 0 for n in times)):
            raise ValueError("expected one positive duration per frame")
        folder = tmp / "capture"
        folder.mkdir()
        frames = []
        seen = set()
        for i, elapsed in enumerate(times):
            path = tmp / f"{i:04d}.rgba"
            if path.is_symlink() or not path.is_file() or path.stat().st_size != size[0]*size[1]*4:
                raise ValueError(f"invalid readback at frame {i}")
            raw = path.read_bytes()
            sha = digest(raw)
            if sha not in seen:
                Image.frombytes("RGBA", size, raw).save(folder / f"{sha}.png")
                if raw != decode(folder, sha, size):
                    raise ValueError("lossless encoding failed")
                seen.add(sha)
            frames.append(dict(rgba_sha256=sha, draw_through_readback_ns=elapsed))
        if len(seen) < minimum:
            raise ValueError(f"only {len(seen)} unique decoded frames, expected at least {minimum}")
        manifest = dict(format=FORMAT, size=list(size), renderer=response["renderer"],
                        adapter_type=response["adapter_type"], timing=response["timing"],
                        inputs=inputs, inputs_sha256=input_hash,
                        frames=frames, unique_decoded_frames=len(seen))
        if backend:
            provenance = response["provenance"]
            if provenance["backend"] != backend or not all(provenance[k] for k in ("build", "driver", "adapter")):
                raise ValueError("invalid renderer provenance")
            manifest.update(provenance=provenance, adapter_sha256=digest(program.read_bytes()))
        (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        folder.rename(output)
        print(json.dumps(manifest))


def load(directory):
    data = json.loads((directory / "manifest.json").read_text())
    dimensions(data["size"])
    if (data["format"] not in (LEGACY, FORMAT)
            or (data["format"] == LEGACY and data["size"] != list(native_draw.SIZE))
            or validate(data["inputs"]) != data["inputs_sha256"]
            or len(data["inputs"]) != len(data["frames"])
            or len({frame["rgba_sha256"] for frame in data["frames"]}) != data["unique_decoded_frames"]):
        raise ValueError("invalid capture metadata")
    return data


def compare(left, right, tolerance=0):
    if not 0 <= tolerance <= 255:
        raise ValueError("expected a channel tolerance in 0..255")
    a, b = load(left), load(right)
    if a["size"] != b["size"]:
        raise ValueError("capture dimensions differ")
    if a["inputs_sha256"] != b["inputs_sha256"]:
        raise ValueError("input sequences differ, rerun capture with --inputs baseline/manifest.json")
    changes = []
    peak = 0
    for i, (x, y) in enumerate(zip(a["frames"], b["frames"], strict=True)):
        before = decode(left, x["rgba_sha256"], tuple(a["size"]))
        after = decode(right, y["rgba_sha256"], tuple(a["size"]))
        if before != after:
            from PIL import Image, ImageChops
            size = tuple(a["size"])
            delta = ImageChops.difference(Image.frombytes("RGBA", size, before),
                                          Image.frombytes("RGBA", size, after))
            maximum = max(hi for _, hi in delta.getextrema())
            peak = max(peak, maximum)
            if maximum <= tolerance:
                continue
            r, g, blue, alpha = delta.split()
            mask = ImageChops.lighter(ImageChops.lighter(r, g), ImageChops.lighter(blue, alpha))
            count = sum(mask.histogram()[tolerance+1:])
            first = next(j for j, value in enumerate(mask.tobytes()) if value > tolerance)
            changes.append(dict(frame=i, changed_pixels=count, max_channel_delta=maximum,
                                first_pixel=[first % size[0], first // size[0]]))
    print(json.dumps(dict(frames=len(a["frames"]), differences=changes,
                          channel_tolerance=tolerance, max_channel_delta=peak)))
    return int(bool(changes))
