"""Replay the application-owned barrier, impulse and landing course."""
import ctypes as c
import json
import math
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
lib = c.CDLL(str(root / "motion.so"))
lib.impact_trace.argtypes = [c.c_uint32] + [c.c_float]*5 + [c.c_void_p, c.c_size_t]


def run(args):
    raw = (c.c_float * 3780)()
    if lib.impact_trace(*args,raw,len(raw)) != 210:
        raise ValueError("Invalid probe, impulses, air acceleration, friction or restitution")
    return [list(raw[i:i+18]) for i in range(0,len(raw),18)]


def check(args):
    rows = run(args)
    assert rows == run(args)
    # The solver stays outside the near face even when the whole wall is crossed by the request.
    last = [-1.5,1.01,0]
    for r in rows:
        assert all(map(math.isfinite,r))
        assert r[0] >= -2.74001 and r[1] >= .49999
        for axis in range(3):
            assert abs(r[axis]-last[axis]-r[4+axis*2]) < 2e-6
        last = r
    wall = next(i for i,r in enumerate(rows) if r[14]>0)
    hit = rows[wall]
    assert hit[15]>.999 and hit[3]<hit[4] and abs(hit[11]-hit[14]*args[5])<.001
    if args[0]:
        assert wall==0 and hit[3]<-4 and abs(hit[4]+1.23)<.001
    else:
        assert wall==27 and abs(hit[14]-4)<.001
    landing = next(i for i,r in enumerate(rows) if r[13]==2)
    assert rows[landing][16]>0 and abs(rows[landing][12])<.001
    assert all(r[13]==2 for r in rows[landing:])
    slip = max(abs((r[2]-rows[landing][2])-(r[17]-rows[landing][17])) for r in rows[landing:])
    assert slip<.001
    stop = next((i for i in range(max(120,landing),210) if abs(rows[i][11])<1e-4),None)
    print(f"{args} wall X {hit[3]:.4f} m requested, {hit[4]:.4f} m resolved, "
          f"landing tick {landing} at {rows[landing][16]:.3f} m/s, stop {stop}, deck slip {slip*1000:.3f} mm")
    return dict(args=args,rows=rows,stop=stop,landing=landing)


if __name__ == "__main__":
    if len(sys.argv)==7:
        try:
            rows = run([int(sys.argv[1]),*map(float,sys.argv[2:])])
        except ValueError as e:
            sys.exit(str(e))
        print("tick x y z requested-X resolved-X requested-Y resolved-Y velocity-X velocity-Y support closing landing")
        for i,r in enumerate(rows):
            print(i,*(round(r[j],5) for j in (0,1,2,3,4,5,6,11,12,13,14,16)))
    elif len(sys.argv)==2:
        cases = [check(a) for a in [
            [0,10,8,3,6,0], [0,10,8,0,6,0], [0,10,8,8,6,0],
            [0,10,8,3,12,0], [0,10,8,3,6,.5], [0,10,0,3,6,0], [1,10,8,3,6,0],
        ]]
        base,coast,steer,brake,rebound,ledge,fast = cases
        assert base["landing"]==99 and abs(base["rows"][99][16]-4.9925)<.001
        assert base["stop"]==149 and brake["stop"]==134
        assert coast["rows"][70][11]>base["rows"][70][11]>steer["rows"][70][11]
        assert rebound["rows"][27][11]>1.99
        assert ledge["rows"][45][13]==1 and ledge["rows"][78][13]==0 and ledge["landing"]==94
        buf = (c.c_float*3780)()
        assert not lib.impact_trace(0,10,8,3,6,0,buf,3779)
        assert not lib.impact_trace(0,10,8,math.nan,6,0,buf,3780)
        assert not lib.impact_trace(1,10,8,3,6,1,buf,3780)
        Path(sys.argv[1]).write_text(json.dumps(cases,allow_nan=False))
    else:
        sys.exit("impact.py fast(0/1) horizontal(6–14) vertical(0–12) air(0–10) friction(3–15) rebound(0–0.75, zero for fast)")
