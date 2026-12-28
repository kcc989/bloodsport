"""Summarize 100 measured frames from the two optional benchmarks."""
import json
from pathlib import Path

out = Path(__file__).resolve().parents[2] / "target/rig-view"
native = {"1": [], "10": [], "50": []}
for line in (out / "native.log").read_text().splitlines():
    if line.startswith("ns "):
        _, count, *times = line.split()
        native[count].append([int(t)/1e6 for t in times])


def summarize(batches):
    result = {}
    for count, times in batches.items():
        assert len(times) == 100
        result[count] = [[round(sorted(c)[i], 4) for i in (49, 94, 98)] for c in zip(*times)]
    return result


print(json.dumps({
    "unit": "ms", "percentiles": [50, 95, 99],
    "nativeColumns": ["Blood frame", "encode and submit", "start through device poll"],
    "native": summarize(native),
    "webColumns": ["frame interval", "pump through submit", "pump through queue completion callback"],
    "web": summarize(json.loads((out / "web.json").read_text())),
}, indent=2))
