"""Measure actual app frame delivery independently of simulation time."""
import hashlib
from io import BytesIO
import json

from adapters import canonical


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


def write(folder, requests, trace, fps, count):
    checks = json.loads((folder / "checks.json").read_bytes())
    frames, unique = [], set()
    for i, (start, end) in enumerate(requests):
        name = f"{i:04d}.png"
        digest = checks["screenshots_sha256"][name]
        image = decode(folder / name, digest)
        decoded = hashlib.sha256(image.tobytes()).hexdigest()
        unique.add((image.size, decoded))
        deadline = (i+1) * 10**9 // fps
        frames.append(dict(tick=i, size=image.size, png_sha256=digest, rgba_sha256=decoded,
                           start_ns=start, received_ns=end, deadline_ns=deadline,
                           late_ns=max(0, end-deadline), state_hash=trace["ticks"][i]["state_hash"]))
    times = [row["received_ns"] for row in frames]
    # Include the final frame slot even when the last reply arrives early.
    duration = max(times[-1], (len(times)*10**9 + fps-1) // fps)
    gaps = [b-a for a,b in zip([0]+times, times)]
    report = dict(format="bloodsport.sequence.1", requested_fps=fps, requested_frames=count,
                  scope="first request through final player PNG acknowledgement",
                  elapsed_ns=times[-1], rate_window_ns=duration, delivered_per_second=len(times)*1e9/duration,
                  distinct_per_second=len(unique)*1e9/duration, distinct_frames=len(unique),
                  all_slots_met=(len(unique) == count and all(row["late_ns"] == 0 for row in frames)),
                  late_frames=sum(row["late_ns"] > 0 for row in frames),
                  max_gap_ns=max(gaps), frames=frames,
                  trace_sha256=hashlib.sha256((folder / "trace.json").read_bytes()).hexdigest())
    (folder / "sequence.json").write_text(canonical(report) + "\n")
    return {key: value for key, value in report.items() if key != "frames"}
