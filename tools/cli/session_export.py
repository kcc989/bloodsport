"""Export a narrowly selected projection of a live recording. No recursive copies."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import adapters
import film
import recordings


def read(path, limit):
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= limit:
        raise ValueError("expected a bounded local session file")
    return json.loads(path.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def visible_pixels(image):
    from PIL import Image
    clean = Image.new("RGBA", image.size)
    clean.alpha_composite(image)
    return clean


def export(args):
    source = args.session
    if source.is_symlink() or not source.is_dir() or args.output.exists() or args.output.is_symlink():
        raise ValueError("use a local recording and a new export path")
    trace = read(source / "trace.json", 64 * 1024**2)
    checks = read(source / "checks.json", 16 * 1024**2)
    count = len(recordings.ticks(trace))
    expected = {f"{i:04d}.png" for i in range(count)}
    if count > 64 or set(checks["screenshots_sha256"]) != expected:
        raise ValueError("expected one screenshot per action and up to 64 actions")
    failed = set()
    for check in checks["assertions"]:
        if (type(check["tick"]) is not int or not 0 <= check["tick"] < count
                or type(check["pass"]) is not bool):
            raise ValueError("invalid assertion metadata")
        if not check["pass"]:
            failed.add(check["tick"])
    if args.inputs_from:
        suite = read(args.inputs_from, 1024**2)
        if (suite["name"] != trace["example"] or suite["trace_schema"] != trace["trace_schema"]
                or type(suite["record_actions"]) is not dict
                or any(type(x) is not str or not 1 <= len(x) <= 64
                       or x not in suite["record_actions"] for x in trace["inputs"])):
            raise ValueError("session does not match named actions in selected suite")
    rows, files, unique = [], {}, set()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.parent) as tmp:
        folder = Path(tmp) / "export"
        folder.mkdir()
        for i, name in enumerate(sorted(expected)):
            image = film.decode(source / name, checks["screenshots_sha256"][name])
            # Rebuild from visible pixels, dropping metadata and hidden RGB under zero alpha.
            clean = visible_pixels(image)
            digest = sha(clean.tobytes())
            unique.add((clean.size, digest))
            rows.append(dict(index=i, size=clean.size, rgba_sha256=digest, failed=i in failed))
            if args.include_frames:
                clean.save(folder / name, format="PNG")
                files[name] = sha((folder / name).read_bytes())
        if args.inputs_from:
            data = (adapters.canonical(trace["inputs"]) + "\n").encode()
            (folder / "inputs.json").write_bytes(data)
            files["inputs.json"] = sha(data)
        result = dict(format="bloodsport.session-export.1", distinct_frames=len(unique),
                      frames=rows, files_sha256=files)
        (folder / "manifest.json").write_text(adapters.canonical(result) + "\n")
        folder.rename(args.output)
    print(adapters.canonical(dict(frames=count, distinct_frames=len(unique), files=len(files))))
