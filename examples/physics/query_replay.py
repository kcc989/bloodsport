"""Replay exact float bit patterns and store native query verdicts for Chromium."""
import ctypes as c
import math
import os
from pathlib import Path
import random
import struct
import sys

def bits(x):
    return struct.unpack("<I",struct.pack("<f",x))[0]

def number(word):
    return struct.unpack("<f",struct.pack("<I",word))[0]

def accepts(op,word):
    x=number(word)
    if not math.isfinite(x) or abs(x)>1e6:
        return False
    if op in (0,7):
        return x>=0
    if op in (1,2,5,8):
        return abs(x)>number(bits(1e-8))
    if op in (3,4,11):
        return number(bits(.001))<=x<=10000
    if op==9:
        return abs(x)<=number(bits(math.pi))
    return True

seed=int(os.environ.get("QUERY_SEED","0xb100d"),0)
rng=random.Random(seed)
edges=[0,1,0x007fffff,0x00800000,0x7f7fffff,0x7f800000,0x7fc00000,0x7f800001]
for value in (1e-8,.001,1,math.pi,10000,1000000):
    edges.extend(bits(value)+i for i in (-1,0,1))
words=edges+[w|0x80000000 for w in edges]+[rng.getrandbits(32) for _ in range(256)]
cases=[(op,word) for op in range(12) for word in words]
rng.shuffle(cases)
n=len(cases)
lib=c.CDLL(str(Path(sys.argv[1]).resolve()))
fn=lib.query_replay
fn.argtypes=[c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t]
fn.restype=c.c_uint32
src=(c.c_uint32*(2*n))(*(w for row in cases for w in row))
dst=(c.c_uint32*n)()
assert fn(src,len(src)-1,dst,n)==0
assert fn(src,len(src),dst,n)==1
for i,(op,word) in enumerate(cases):
    assert dst[i]==accepts(op,word),(seed,i,op,hex(word),number(word),dst[i])
out=Path(sys.argv[2])
(out/'query.bin').write_bytes(bytes(src)+bytes(dst))
print(f'Query seed {seed:#x}, {n} cases, {n-sum(dst)} rejections and {n} recovery checks')
