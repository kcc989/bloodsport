"""Read Helios native timing output and check retained renders for exact equality."""
import argparse
import json
import math
from pathlib import Path
from statistics import median

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("log",type=Path)
parser.add_argument("--require-hardware",action="store_true")
opts=parser.parse_args()
lines=opts.log.read_text().splitlines()
name,= [line[8:] for line in lines if line.startswith("Adapter ")]
kind,= [line[5:] for line in lines if line.startswith("Type ")]
if opts.require_hardware and (kind not in ("discrete","integrated") or
        any(word in name.lower() for word in ("swiftshader","llvmpipe","lavapipe","software"))):
    raise SystemExit(f"Hardware adapter required, got {kind} {name}")
out=Path(__file__).resolve().parents[3]/"target/field"
for i in range(10):
    frame=(out/f"helios-{i}.rgba").read_bytes()
    if len(frame)!=640*384*4 or frame!=(out/f"helios-{i}.reuse").read_bytes():
        raise SystemExit(f"Retained image differs at case {i}")
    if i==3 and frame!=(out/"helios-3.grade").read_bytes():
        raise SystemExit("Grade-only image differs")
stats={}
for phase,label in ((1,"full"),(4,"retained"),(5,"grade")):
    values=sorted(float(line.split()[3]) for line in lines if line.startswith(f"helios phase {phase} "))
    if len(values)!=12 or not all(math.isfinite(x) and x>=0 for x in values):
        raise SystemExit(f"Expected 12 samples for {label}")
    # Same linearly interpolated percentile as the Chromium report.
    stats[label]=dict(p50=median(values),p95=values[10]+.45*(values[11]-values[10]))
print(json.dumps(dict(adapter=name,adapterType=kind,wallMs=stats),indent=2))
