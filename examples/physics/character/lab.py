"""Native motion lab. Run from the staged character directory."""
import ctypes as c
import json
import math
from pathlib import Path
import sys
import time

root = Path(__file__).resolve().parent
lib = c.CDLL(str(root/"motion.so"))
buffer = [c.c_void_p, c.c_size_t]
lib.stride_samples.argtypes = buffer
lib.course_open.argtypes = [c.c_uint32]+buffer
lib.course_open.restype = c.c_uint32
lib.course_tick.argtypes = [c.c_uint32]+[c.c_float]*4+buffer
lib.course_close.argtypes = [c.c_uint32]
samples = (c.c_float*660)()
assert lib.stride_samples(samples,659)==0
assert lib.stride_samples(samples,660)==60
assert abs(sum(samples[::11])-1.4)<1e-5
assert [(i, samples[i*11+1]) for i in range(60) if samples[i*11+1]]==[(0,1),(29,2)]
lib.stride_pose.argtypes = [c.c_uint32,c.c_float]+buffer+buffer
adjusted = (c.c_float*9)()
for i in range(60):
    assert lib.stride_pose(i,1,samples,660,adjusted,9)
    assert all(abs(a-b)<1e-5 for a,b in zip(adjusted,samples[11*i+2:11*i+11]))
    assert lib.stride_pose(i,0,samples,660,adjusted,9)
    for k in (1,5):
        assert adjusted[k]+.055<.26 and adjusted[k+2]+.15<.26
    for n in range(1,11):
        weight = n/10
        assert lib.stride_pose(i,weight,samples,660,adjusted,9)
        for k in (1,5):
            assert max(adjusted[k]+.055,adjusted[k+2]+.15)<.31+.36*weight
    pose = samples[i*11:i*11+11]
    for k in [3,7]:
        x,y,a,b = pose[k:k+4]
        assert abs(math.hypot(x,y-pose[2])-.52)<1e-5 and abs(math.hypot(x-a,y-b)-.52)<1e-5


def run(mode, commands, interactive=False):
    state = (c.c_float*16)()
    w = lib.course_open(mode,state,16)
    assert w
    frames = []
    try:
        for count,x,z,limit,gain in commands:
            for _ in range(count):
                j = len(frames)%60*11
                assert lib.course_tick(w,x,z,limit,gain*samples[j],state,16)
                assert all(map(math.isfinite,state))
                assert abs(state[6]-state[7]-state[8]) < 1e-6
                frames.append(list(state))
                if interactive and samples[j+1]:
                    print("cue",["left","right"][int(samples[j+1])-1],"support",int(state[9]))
            if interactive:
                print(f"frame {len(frames)}  xyz {state[0]:.3f} {state[1]:.3f} {state[2]:.3f}  "
                      f"root {state[6]:.4f} m  achieved {state[7]:.4f} m  wall {bool(state[15])}")
    finally:
        assert lib.course_close(w)
        assert not lib.course_close(w)
    return frames


def commands():
    print("ticks target-X target-Z acceleration-limit root-gain  (example 120 0 0 5 1)")
    while True:
        line = input("> ").strip()
        if line=="quit":
            return
        try:
            n,x,z,a,g = map(float,line.split())
            if 1<=n<=600 and abs(x)<=4 and abs(z)<=4 and 0<=a<=20 and 0<=g<=2:
                yield int(n),x,z,a,g
            else:
                print("Use 1–600 ticks, ±4 m/s targets, 0–20 m/s², gain 0–2")
        except ValueError:
            print("Enter five numbers or quit")


if len(sys.argv)==1:
    run(int(input("0 wall / 1 turntable / 2 gentle / 3 steep / 4 ledge: ")),commands(),True)
else:
    cases = []
    for mode,inputs in [
        (0,[[120,0,0,5,1],[52,0,2,8,1],[25,0,0,8,1]]),
        (0,[[30,1.5,0,3,0],[30,0,0,3,0],[30,0,-1.5,3,0],[30,0,0,3,0]]),
        (1,[[120,0,0,5,0]]),
        (2,[[60,0,0,5,1]]),
        (3,[[30,0,0,5,0]]),
        (4,[[90,0,0,5,1]])
    ]:
        f = run(mode,inputs)
        cases.append(dict(mode=mode,inputs=inputs,frames=f))
    wall,drive,deck,gentle,steep,edge = [c["frames"] for c in cases]
    requested = sum(f[6] for f in wall[:120])
    achieved = sum(f[7] for f in wall[:120])
    assert abs(requested-2.8)<1e-5 and abs(achieved-2.14)<.002
    assert sum(f[15] for f in wall[:120])>20 and wall[119][8]>.018
    assert wall[-1][2]>1.6 and wall[-1][0]>2.9 and wall[-1][15]==0
    for tick,index,target in [(29,3,1.5),(59,3,0),(89,5,-1.5),(119,5,0)]:
        assert abs(drive[tick][index]-target)<1e-5
    assert abs(drive[-1][0]-.75)<.001 and abs(drive[-1][2]+.75)<.001
    assert all(abs(math.hypot(f[0],f[2])-1.5)<.001 and f[9]==1 and f[7]==0 for f in deck)
    assert abs(deck[-1][0]-1.5*math.cos(3))<.001
    assert all(f[9]==1 for f in gentle) and abs(gentle[-1][1]-.53)<.01
    assert all(f[9]==2 for f in steep) and steep[-1][4]<-2
    assert edge[0][9]==1 and edge[-1][9]==0 and edge[-1][1]<-1
    print(f"617 native frames, wall root {requested:.4f} m requested, {achieved:.4f} m achieved")
    lib.course_batch.argtypes = [c.c_uint32,c.c_uint32]+buffer+buffer
    state = (c.c_float*16)()
    batch = (c.c_float*512)()
    w = lib.course_open(0,state,16)
    times = []
    for frame in range(70):
        start = time.perf_counter_ns()
        assert lib.course_batch(w,frame,samples,660,batch,512)==128
        if frame>=10:
            times.append((time.perf_counter_ns()-start)/1e6)
    assert lib.course_close(w)
    times.sort()
    print(f"128 motion controllers native p50 {times[29]:.3f} ms p95 {times[56]:.3f} ms")
    assert all(abs(v)<1e-5 for v in batch[3::4])
    Path(sys.argv[1]).write_text(json.dumps(dict(samples=list(samples),cases=cases,batch=list(batch)),allow_nan=False))
