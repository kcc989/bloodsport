"""Report p95 completion and optional pass timestamps without conflating them."""
import json
from pathlib import Path
import sys

lines = Path(sys.argv[1]).read_text().splitlines()
adapter, kind = lines[0][8:], lines[1][5:]
period = float(lines[2].split()[1])
output = dict(adapter=adapter, adapterType=kind, nsPerTick=period or None, p95ms={})
for count in [1, 10, 50]:
    frames = [line.split()[2:] for line in lines if line.startswith(f"frame {count} ")]
    assert len(frames) == 20 and all(len(row) == (4 if period else 1) for row in frames)
    result = {}
    for stage, values in zip(["completion", "skin", "shadow", "camera"], zip(*frames)):
        result[stage] = None if "unavailable" in values else sorted(map(float, values))[18]
    output["p95ms"][count] = result

for source in sys.argv[2:]:
    coverage = {}
    for line in Path(source).read_text().splitlines():
        if line.startswith("coverage "):
            _, count, tick, pixels, hits, peak = line.split()
            coverage.setdefault(count, []).append([int(tick), int(pixels), int(hits), int(peak)])
    assert len(coverage) == 3 and all(len(rows) == 3 for rows in coverage.values())
    output[Path(source).stem] = coverage
print(json.dumps(output, indent=2))
