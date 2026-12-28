import csv
import sys
from collections import defaultdict
from math import ceil

groups = defaultdict(list)
sums = {}
with open(sys.argv[1]) as f:
    for name, count, *samples, checksum in csv.reader(f):
        groups[name, count].append([int(s) for s in samples])
        sums[name, count] = float(checksum)
for group, samples in groups.items():
    assert len(samples) == 200
    print(*group, "ms p50/p95/p99", "checksum", sums[group])
    for stage, column in zip(("palette", "positions", "frames", "pack", "total"), zip(*samples)):
        if group[0] == "prepared" and stage in ("positions", "frames"):
            continue
        if group[0] == "prepared" and stage == "pack":
            stage = "fused"
        data = sorted(column)
        print(stage, *(round(data[ceil(len(data)*p/100)-1]/1e6,4) for p in (50,95,99)))
for count in ("1", "10", "50"):
    assert abs(sums["reference", count] - sums["prepared", count]) < 0.001
