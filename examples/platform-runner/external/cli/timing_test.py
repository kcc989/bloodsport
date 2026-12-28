"""Independent integer deadline oracle. Stamps use the input clock in nanoseconds."""
if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

import struct
import subprocess

def compare(rows,mode,web=None):
    assert mode in ("skip","defer")
    frame_count=steps=skips=peak=maximum=rejected=resizes=pauses=presses=releases=0
    start=None
    queued=[]
    delivered=[]
    held=False
    def drain(cutoff,frame):
        nonlocal presses,releases,held
        while queued and queued[0][0]<=cutoff:
            t,kind=queued.pop(0)
            delivered.append((kind,cutoff,frame-t))
            if held != (kind==1):
                held=kind==1
                presses+=int(held)
                releases+=int(not held)

    rows=[(*r,r[0]) if len(r)==4 else r for r in rows]
    for t,kind,a,b,observed in rows:
        if kind==5 and start is None:
            start=last=t
            done=0
        elif kind==6:
            resizes+=1
        elif kind==4 and start is not None:
            drain(t,observed)
            releases+=int(held)
            held=False
            start=None
            pauses+=1
        elif kind in (1,2):
            assert start is not None and a==14
            queued.append((t,kind))
        elif kind==0 and start is not None:
            if t<last:
                rejected+=1
                continue
            last=t
            frame_count+=1
            total=(t-start)*60//10**9
            count=min(total-done,3)
            extra=total-done-count
            if mode=="skip":
                skips+=extra
                done+=extra
            else:
                peak=max(peak,extra)
            maximum=max(maximum,count)
            steps+=count
            for _ in range(count):
                done+=1
                drain(start+(done*10**9+59)//60,t)
    assert not queued
    stats=(frame_count,steps,skips,peak,maximum,rejected,resizes,pauses,presses,releases)
    expected=struct.pack("<10Q",*stats)+b"".join(struct.pack("<3Q",*e) for e in delivered)
    trace=b"".join(struct.pack("<QiiiQ",*row) for row in rows)
    native=subprocess.check_output(["./pulse-replay","K4",mode],input=trace,timeout=5)
    assert native==expected,(mode,stats,struct.unpack_from("<10Q",native))
    if web:
        assert web(trace,mode)==expected
    return stats,delivered

def fixture(web=None):
    rows=[(0,5,0,0),(1,1,14,0),(16666666,0,0,0),(16666667,2,14,0),
          (16666667,0,0,0),(16666668,1,14,0),(40000000,6,800,450),
          (240000000,2,14,0),(240000000,1,14,0),(250000000,0,0,0),
          (100000000,0,0,0)]+[(250000000,0,0,0)]*4+[
          (260000000,4,0,0),(5000000000,0,0,0),(5000000001,5,0,0),
          (5000000001,1,14,0),(5016666668,0,0,0),(5016666669,4,0,0)]
    for mode in ("skip","defer"):
        stats,events=compare(rows,mode,web)
        assert stats[4:]==(3,1,1,2,4,4)
        assert events[2][1]==(33333334 if mode=="defer" else 216666667)
        assert stats[2:4]==((0,11) if mode=="defer" else (11,0))
    print("60 Hz stall, inclusive ties, rewind rejection, resize and pause passed both policies")

if __name__=="__main__":
    fixture()
    for rows in ([(0,5,0,0)]+[(1,1,14,0)]*65+[(2,4,0,0)],
                 [(0,5,0,0),(1,1,14,0)],[(2,5,0,0),(1,4,0,0)]):
        trace=b"".join(struct.pack("<QiiiQ",*r,r[0]) for r in rows)
        result=subprocess.run(["./pulse-replay","K4","defer"],input=trace,capture_output=True)
        assert result.returncode!=0 and not result.stdout
