"""Nearest ranks within each process and pooled across three fresh runs."""
import csv
import sys
from collections import defaultdict
from math import ceil, isclose

groups = defaultdict(list)
sums = {}
with open(sys.argv[1]) as f:
    for name, count, *samples, checksum in csv.reader(f):
        values = [int(s) for s in samples]
        assert len(values) == 5 and min(values) >= 0 and values[-1] > 0
        groups[name, count].append(values)
        assert sums.setdefault((name,count), float(checksum)) == float(checksum)


def quantiles(samples):
    data = sorted(samples)
    return " / ".join(f"{data[ceil(len(data)*p/100)-1]/1e6:.4f}" for p in (50,95,99))


print("Wall milliseconds p50 / p95 / p99. Three processes, 12 warmups then 200 samples each.")
for count in ("1", "10", "50"):
    for mode in ("reference","prepared","draw"):
        samples = groups[mode,count]
        assert len(samples) == 600
        assert isclose(sums["reference", count], sums[mode, count], abs_tol=0.001)
        print(mode, count, "checksum", sums[mode,count])
        for start in range(0,600,200):
            print("trial",start//200+1,quantiles([row[-1] for row in samples[start:start+200]]))
        for stage, column in zip(("palette","positions","frames","pack","total"), zip(*samples)):
            if mode != "reference":
                if stage in ("positions","frames"):
                    continue
                if stage == "pack":
                    stage = "fused"
            print(stage, quantiles(column))
