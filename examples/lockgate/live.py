"""Run the scripted listener and live simulation on the SDL output device."""
import argparse
import ctypes as c
from pathlib import Path
from time import perf_counter

parser=argparse.ArgumentParser()
parser.add_argument("--blocks",type=int,choices=range(2,9),default=3)
args=parser.parse_args()
folder=Path(__file__).resolve().parents[2]/"target/lockgate"
run=c.CDLL(str(folder/"run.so")).lockgate_run
run.argtypes=[c.c_uint32,c.c_uint32,c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t]
run.restype=c.c_bool
trace=(c.c_float*20000)()
stats=(c.c_float*10)()
start=perf_counter()
if not run(0,args.blocks,trace,len(trace),stats,len(stats)):
    raise SystemExit("Simulation or SDL playback failed")
print("live seconds",perf_counter()-start,list(stats))
assert stats[6]==stats[7]==4
assert bytes(trace)==(folder/"native.bin").read_bytes()
