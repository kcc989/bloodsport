"""Validate the paired native run before reporting any timings."""
import argparse
import json
import math
from pathlib import Path
from statistics import median


def require(condition, message):
    if not condition:
        raise ValueError(message)


def report(lines, hardware):
    def field(prefix):
        matches = [s[len(prefix):] for s in lines if s.startswith(prefix)]
        require(len(matches) == 1, "Expected exactly one " + prefix)
        return matches[0].strip()

    adapter = field("Adapter ")
    kind = field("Type ")
    software = kind == "cpu" or any(name in adapter.lower() for name in
        ("swiftshader", "llvmpipe", "lavapipe", "software", "warp", "basic render driver"))
    if hardware:
        require(adapter and kind in ("discrete", "integrated") and not software,
                f"Hardware adapter required, got {kind} {adapter}")
    status = field("queries ")
    period = float(field("timestamp_ns_per_tick "))
    timed = status == "enabled"
    require(status in ("enabled", "disabled", "unsupported") and math.isfinite(period)
            and (period > 0 if timed else period == 0), "Invalid timestamp status")
    require(lines[-1] == "verified 44 moving pairs", "Missing image checks or incomplete run")
    stages = ["prepare", "upload", "record", "completion", "skin", "shadow", "camera"]
    frames = {}
    for line in lines:
        if not line.startswith("crowd "):
            continue
        row = line.split()
        require(len(row) == (14 if timed else 11), "Unexpected timestamp columns")
        actors, visible, step, shared, poses, size = map(int, row[1:7])
        key = actors, shared, step
        require(actors in (50, 200) and visible == actors and 0 <= step < 22 and
                shared in (0, 1) and key not in frames, "Unexpected or duplicate frame")
        require(poses == (min(120, actors) if shared else actors) and
                size == 176 + 16*actors + 1976*poses, "Unexpected pose count or upload")
        values = list(map(float, row[7:]))
        require(all(math.isfinite(x) and x >= 0 for x in values[:4]) and
                all(math.isfinite(x) and (x > 0 or x == -1) for x in values[4:]),
                "Invalid phase timing")
        frames[key] = size, poses, dict(zip(stages, values))
    require(len(frames) == 88, "Expected 44 pairs")
    results = []
    for n in (50, 200):
        for shared in (0, 1):
            group = [frames[n, shared, step] for step in range(2, 22)]
            phases = {}
            for label in stages:
                data = sorted(frame.get(label, -1) for _, _, frame in group)
                # A zero-width or reversed device interval is unavailable.
                phases[label] = None if data[0] < 0 else dict(p50=median(data), p95=data[18])
            results.append(dict(actors=n, shared=bool(shared), poses=group[0][1],
                                uploadBytes=group[0][0], ms=phases))
    return dict(adapter=adapter, adapterType=kind, recognizedSoftware=software,
                timestampQuery=status, nsPerTick=period or None, warmups=2, samples=20,
                verifiedPairs=44, results=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--require-hardware", action="store_true")
    mode.add_argument("--allow-software", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(report(args.log.read_text().splitlines(), args.require_hardware), indent=2))
    except ValueError as error:
        parser.error(str(error))
