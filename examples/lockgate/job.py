"""One private native solver. Only the ready/start handshake and final result cross pipes."""
import ctypes as c
import json
from pathlib import Path
import sys
from time import perf_counter

count,spike=map(int,sys.argv[1:])
job=c.CDLL(str(Path.cwd()/"run.so")).lockgate_job
job.argtypes=[c.c_uint32]*3+[c.c_void_p,c.c_size_t]
job.restype=c.c_bool
stage=(c.c_float*18)()
print("ready",flush=True)
if sys.stdin.buffer.read(1)!=b"\x01":
    sys.exit(1)
print("started",flush=True)
start=perf_counter()
if not job(0,count,spike,stage,18):
    sys.exit(1)
print(json.dumps(dict(summary=list(stage),jobs=[(perf_counter()-start)*1000])))
