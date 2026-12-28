"""Run the installed native proof and report optional pass timestamps as JSON."""
import json
import subprocess
from pathlib import Path

script=Path(__file__).with_name("native.sh")
lines=subprocess.check_output([script,"--measure-aperture"],text=True).splitlines()
adapter=next(line[8:] for line in lines if line.startswith("Adapter "))
kind=next(line[5:] for line in lines if line.startswith("Type "))
features=next(line.split() for line in lines if line.startswith("BC1 "))
bc,queries=map(int,features[1::2])
samples=[list(map(int,line.split()[1:])) for line in lines if line.startswith("ns ")]
if len(samples)!=(25 if queries else 0) or any(len(row)!=5 for row in samples):
    raise RuntimeError("Missing timing samples")
stages={}
for key,values in zip(["plan","encode_submit","prepare","compact","render"],zip(*samples)):
    values=sorted(values)
    # Do not convert equal or reversed timestamp pairs into zero-cost passes.
    stages[key]=dict(p50=values[12],p95=values[23],max=values[-1]) if values[0]>0 else None
print(json.dumps(dict(workload="aperture",adapter=adapter,device_type=kind,bc1=bool(bc),
                      timestamp_query=bool(queries),resources=16,candidates=2560,
                      width=512,height=320,warmup=5 if queries else 0,samples=len(samples),
                      stage_ns=stages or None),indent=2))
