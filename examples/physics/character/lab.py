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
lib.course_open.restype = c.c_uint64
lib.course_tick.argtypes = [c.c_uint64]+[c.c_float]*4+buffer
lib.terrain_pose.argtypes = [c.c_uint64,c.c_uint32]+buffer*3
lib.course_close.argtypes = [c.c_uint64]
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


def run(mode, commands, interactive=False, snap=.45):
    state = (c.c_float*24)()
    w = lib.course_open(mode,state,24)
    assert w
    if mode==7:
        state[20]=snap
    frames = []
    pose = (c.c_float*32)()
    try:
        for count,x,z,limit,gain in commands:
            for _ in range(count):
                j = len(frames)%60*11
                assert lib.course_tick(w,x,z,limit,gain*samples[j],state,24)
                assert all(map(math.isfinite,state))
                assert abs(state[6]-state[7]-state[8]) < 1e-6
                assert lib.terrain_pose(w,j//11,samples,660,state,24,pose,32)
                assert all(map(math.isfinite,pose))
                frames.append(list(state[:20])+list(pose)+list(state[20:]))
                if interactive and samples[j+1]:
                    print("cue",["left","right"][int(samples[j+1])-1],"support",int(state[9]))
            if interactive:
                print(f"frame {len(frames)}  xyz {state[0]:.3f} {state[1]:.3f} {state[2]:.3f}  "
                      f"root {state[6]:.4f} m  achieved {state[7]:.4f} m  wall {bool(state[15])} feet {int(pose[14])} {int(pose[15])} relative X {state[16]:.4f} m snap {state[22]:.4f} m air ticks {int(state[23])}")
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


lib.drive_trace.argtypes = [c.c_uint32]+[c.c_float]*4+buffer


lib.drive_policy.argtypes = [c.c_uint32]+lib.drive_trace.argtypes
lib.rest_check.argtypes = buffer

def drive(slope, accel, friction, drag, degrees):
    data = (c.c_float*1260)()
    assert lib.drive_trace(slope,accel,friction,drag,math.radians(degrees),data,1260)==180
    assert all(map(math.isfinite,data))
    rows = [list(data[i:i+7]) for i in range(0,len(data),7)]
    stop = next(i for i in range(60,180) if abs(rows[i][2])<1e-5)
    turn = next(i for i in range(60,180) if abs(rows[i][3])<1e-5)
    for i,(_,_,speed,x,z,_,incline) in enumerate(rows):
        angle = min(math.pi/2,math.radians(degrees)*max(0,i-59)/60)
        assert abs(x-math.cos(angle))<1e-5 and abs(z+math.sin(angle))<1e-5
        assert abs(incline-math.cos(math.radians(slope*20)))<.002
        assert -1e-5<=speed<=2.00001
    distance = rows[stop][5]
    drift = rows[-1][5]-distance
    assert 0<=drift<.006
    print(f"Drive on {20*slope} deg, brake from {rows[59][2]:.3f} m/s in {(stop-59)/60:.3f} s over {distance:.5f} m, "
          f"90 deg turn {(turn-59)/60:.3f} s, post-stop travel {drift*1000:.2f} mm")
    held = (c.c_float*1260)()
    assert lib.drive_policy(slope,1,accel,friction,drag,math.radians(degrees),held,1260)==180
    assert held[:7*(stop+1)]==data[:7*(stop+1)]
    for j in (2,3,4):
        assert held[j::7]==data[j::7]
    extra = held[-2]-distance
    assert 0<=extra<.0001
    print(f"Rest requested after braking, post-stop travel {extra*1000:.3f} mm")
    return dict(args=[slope,accel,friction,drag,degrees],data=list(data),held=list(held),distance=distance)


if sys.argv[1:2]==["--drive"]:
    if len(sys.argv)!=7:
        sys.exit("lab.py --drive slope(0/1) acceleration(1–10) friction(2–10) drag(0–3) turn-deg/s(50–360)")
    try:
        slope = int(sys.argv[2])
        accel,friction,drag,turn = map(float,sys.argv[3:])
        if slope not in (0,1) or not (1<=accel<=10 and 2<=friction<=10 and 0<=drag<=3 and 50<=turn<=360):
            raise ValueError
    except ValueError:
        sys.exit("Use grade 0/1, acceleration 1–10, friction 2–10, drag 0–3 and turn rate 50–360")
    drive(slope,accel,friction,drag,turn)
    sys.exit(0)

if len(sys.argv)==1:
    run(int(input("0 wall / 1 turntable / 2 gentle / 3 steep / 4 ledge / 5 steps / 6 moving wall / 7 deck drop: ")),commands(),True)
else:
    drives = [drive(*args) for args in [(0,4,4,0,90),(1,4,4,0,90),(0,6,2,1,180),(0,4,4,2,135)]]
    assert abs(drives[0]["distance"]-29/60)<1e-5
    assert .51<drives[1]["distance"]<.53 and drives[3]["distance"]<drives[0]["distance"]
    assert lib.drive_trace(0,4,4,0,1,(c.c_float*1259)(),1259)==0
    rest = (c.c_float*12)()
    assert lib.rest_check(rest,12)==1
    # Grades of 0, 10, 20 and 35 degrees hold a standing character, with and without the call to rest.
    assert not any(rest[:8])
    assert rest[8]==rest[9] and rest[8]>.001
    assert rest[10]<.0001 and abs(rest[11]+9.81/60)<1e-6
    print("Moving deck peak error (m)",rest[10],"release speed (m/s)",rest[11])
    cases = []
    for mode,inputs in [
        (0,[[120,0,0,5,1],[52,0,2,8,1],[25,0,0,8,1]]),
        (0,[[30,1.5,0,3,0],[30,0,0,3,0],[30,0,-1.5,3,0],[30,0,0,3,0]]),
        (1,[[120,0,0,5,0]]),
        (2,[[60,0,0,5,1]]),
        (3,[[30,0,0,5,0]]),
        (4,[[90,0,0,5,1]]),
        (5,[[150,0,0,5,1]]),
        (6,[[150,0,0,5,1]])
    ]:
        f = run(mode,inputs)
        cases.append(dict(mode=mode,inputs=inputs,frames=f))
    for snap in (0,.25,.45,.85):
        inputs = [[130,0,0,5,0]]
        frames = run(7,inputs,snap=snap)
        cases.append(dict(mode=7,inputs=inputs,frames=frames,snap=snap))
        for tick,height in [(29,.4),(89,.8)]:
            f = frames[tick]
            if snap>=height:
                assert f[9]==1 and height-.004<f[54]<=snap and f[55]==0
            else:
                assert f[9]==0 and f[54]==0 and f[55]==1
                assert all(r[54]==0 for r in frames[tick:tick+35])
        assert abs(frames[-1][1]+.19)<.005 and frames[-1][9]==1
        print("deck limit",snap,"peak airborne ticks",max(r[55] for r in frames))
    wall,drive,deck,gentle,steep,edge,steps,moving = [c["frames"] for c in cases[:8]]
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
    # 20 state fields, then 32 terrain pose fields per frame.
    assert max(math.hypot(r[16],r[17]) for r in deck)<1e-5
    assert max(abs(math.hypot(r[0],r[2])-1.5) for r in deck)<1e-4
    assert all(abs(r[32]-math.cos(math.radians(20)))<1e-5 for r in gentle)
    # Read orientation from each solved socket and verify both rigid links.
    assert all(abs(r[k]+math.tan(math.radians(20)))<1e-5 for r in gentle for k in (36,37))
    assert all(abs(r[k])<1e-5 for r in steep for k in (36,37))
    for case in cases:
        for r in case["frames"]:
            for i in (21,25):
                x,y,u,v = r[i:i+4]
                assert abs(math.hypot(x,y-r[20])-.52)<1e-5
                assert abs(math.hypot(u-x,v-y)-.52)<1e-5
    assert max(abs(r[30]-r[31]) for r in gentle)>.24
    assert all(2 in r[34:36] and 1 not in r[34:36] for r in steep)
    assert any(set(r[34:36])=={0,1} for r in edge) and edge[-1][34:36]==[0,0]
    assert steps[29][31]>.19 and abs(steps[59][1]-1.21)<.005
    assert abs(steps[99][1]-1.41)<.005
    # It rolls over the last edge, and is one tick from the floor.
    assert 1.01<steps[-1][1]<1.05 and steps[-1][4]<-2
    assert abs(steps[-1][0]-3.5)<.002
    assert max(abs(r[k]) for r in steps for k in (38,39))<.00001
    assert moving[99][29]>.3 and wall[99][29]==0
    assert abs(moving[-1][40]-3.025)<.001 and moving[-1][15]==1
    assert abs(moving[-1][40]-moving[-1][0]-.26)<.005
    assert max(r[18] for r in wall[:60])>.99 and wall[119][18]<.05
    print("Deck radius drift",max(abs(math.hypot(r[0],r[2])-1.5) for r in deck),
          "stair X error",abs(steps[-1][0]-3.5),"maximum leg Y residual",max(abs(r[k]) for r in steps for k in (38,39)))
    print(f"1437 native frames, wall root {requested:.4f} m requested, {achieved:.4f} m achieved")
    lib.course_batch.argtypes = [c.c_uint64,c.c_uint32]+buffer+buffer
    state = (c.c_float*24)()
    batch = (c.c_float*512)()
    w = lib.course_open(0,state,24)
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
    Path(sys.argv[1]).write_text(json.dumps(dict(rest=list(rest),drives=drives,samples=list(samples),cases=cases,batch=list(batch)),allow_nan=False))
