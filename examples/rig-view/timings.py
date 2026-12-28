"""Summarize the two optional benchmarks for one or more run directories."""
import json
from pathlib import Path
import sys

out = Path(__file__).resolve().parents[2] / "target/rig-view"


def summarize(batches):
    result = {}
    for count, times in batches.items():
        assert len(times) == 40, (count, len(times))
        result[count] = [[round(sorted(c)[i], 4) for i in (19, 37, 39)] for c in zip(*times)]
    return result


def measurement(run):
    native = {"1": [], "10": [], "50": []}
    for line in (run / "native.log").read_text().splitlines():
        if line.startswith("ns "):
            _, count, *times = line.split()
            native[count].append([int(t)/1e6 for t in times])
    return {"native": summarize(native), "web": summarize(json.loads((run / "web.json").read_text()))}


print(json.dumps({
    "unit": "ms", "percentiles": [50, 95, 99],
    "nativeColumns": ["Blood frame", "encode and submit", "start through device poll"],
    "webColumns": ["frame interval", "pump through submit", "pump through queue completion callback"],
    "runs": {name: measurement(out / name) for name in (sys.argv[1:] or ["robot-gpu-1024"])},
}, indent=2))
