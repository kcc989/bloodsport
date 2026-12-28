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


def load(directory, raw=None):
    data = json.loads(raw if raw is not None else (directory / "manifest.json").read_bytes())
    dimensions(data["size"])
    if (data["format"] not in (LEGACY, FORMAT)
            or (data["format"] == LEGACY and data["size"] != list(native_draw.SIZE))
            or validate(data["inputs"]) != data["inputs_sha256"]
            or len(data["inputs"]) != len(data["frames"])
            or len({frame["rgba_sha256"] for frame in data["frames"]}) != data["unique_decoded_frames"]):
        raise ValueError("invalid capture metadata")
    return data


def compare(left, right, tolerance=0, edge=0, mask=None, output=None):
    import visual
    if not 0 <= tolerance <= 8 or not 0 <= edge <= 8:
        raise ValueError("expected tolerances in 0..8")
    if edge and edge <= tolerance:
        raise ValueError("edge tolerance must exceed channel tolerance")
    manifests = [(path / "manifest.json").read_bytes() for path in (left, right)]
    a, b = (load(path, raw) for path, raw in zip((left, right), manifests))
    if a["size"] != b["size"]:
        raise ValueError("capture dimensions differ")
    if a["inputs_sha256"] != b["inputs_sha256"]:
        raise ValueError("input sequences differ, rerun capture with --inputs baseline/manifest.json")
    size = tuple(a["size"])
    included = visual.coverage(mask, size)
    if output:
        output.mkdir(parents=True)
    sources = [dict(manifest_sha256=digest(raw), renderer=data.get("renderer"),
                    provenance=data.get("provenance"), adapter_sha256=data.get("adapter_sha256"))
               for raw, data in zip(manifests, (a, b))]
    rows = []
    for i, (x, y) in enumerate(zip(a["frames"], b["frames"], strict=True)):
        before = decode(left, x["rgba_sha256"], size)
        after = decode(right, y["rgba_sha256"], size)
        path = output / f"{i:04d}.png" if output else None
        metrics = visual.analyze(before, after, included, tolerance, edge, path)
        rows.append(dict(frame=i, baseline=x["rgba_sha256"], candidate=y["rgba_sha256"], **metrics))
    changes = [row for row in rows if row["changed_pixels"]]
    report = dict(format="bloodsport.visual.v1", frames=len(rows), size=size,
                  inputs_sha256=a["inputs_sha256"], baseline=sources[0], candidate=sources[1],
                  mask_sha256=digest(included.tobytes()) if mask else None,
                  channel_tolerance=tolerance, edge_tolerance=edge,
                  edge_contrast=visual.CONTRAST, edge_fraction=1/visual.EDGE_DENOMINATOR,
                  max_channel_delta=max(row["max_channel_delta"] for row in rows),
                  metrics=rows, differences=changes)
    if output:
        (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))
    return int(bool(changes))
