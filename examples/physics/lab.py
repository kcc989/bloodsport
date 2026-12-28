"""Interactive terminal controller lab and cross-target replay generator."""
import ctypes as c
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[2] / "backends/physics-rapier/target/sandbox"
lib = c.CDLL(str(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else root/"drop.so"))
lib.lab_open.restype = c.c_uint32
lib.lab_tick.argtypes = [c.c_uint32,c.c_float,c.c_float,c.c_float,c.c_void_p,c.c_size_t]
lib.sandbox_control.argtypes = [c.c_uint32]*3+[c.c_float]*3


def run(mode, commands):
    w = lib.lab_open(mode)
    assert w
    state = (c.c_float*10)(mode*2,1.01,0,.75)
    trace = []
    try:
        for count,dx,half,step in commands:
            for _ in range(count):
                assert lib.lab_tick(w,dx,half,step,state,10)
                trace.append(list(state))
            if len(sys.argv)==1:
                print("x %.3f  y %.3f  z %.3f  half %.2f  blocked %d" % tuple(state[:5]),
                      "normal %.2f %.2f %.2f  gap %.4f" % tuple(state[6:]))
    finally:
        assert lib.sandbox_control(w,0,0,0,0,0)
    return trace


def inputs():
    print("Enter frames, horizontal travel/frame, half segment and step height. Example: 20 0.08 0.75 0.4")
    while True:
        line = input("lab> ").strip()
        if line == "quit":
            return
        n,x,h,s = map(float,line.split())
        if 1 <= n <= 600 and abs(x)<=.25 and .25<=h<=.75 and 0<=s<=.6:
            yield int(n),x,h,s


if len(sys.argv)==1:
    run(int(input("0 stairs / 1 turntable: ")),inputs())
else:
    cases = []
    for mode,commands in [
        (1,[[120,0,.75,.4]]),
        (0,[[25,.08,.75,.1]]),
        (0,[[87,.08,.75,.4],[14,.08,.3,.4],[1,0,.75,.4],[23,.08,.3,.4],[1,0,.75,.4]])
    ]:
        t = run(mode,commands)
        cases.append(dict(mode=mode,commands=commands,trace=t))
    deck, curb, stairs = [case["trace"] for case in cases]
    assert all(abs(x*x+z*z-4)<.02 and ny>.99 for x,y,z,_,_,_,_,ny,_,_ in deck)
    assert abs(deck[-1][0]+1.98)<.01 and abs(deck[-1][2]+.282)<.01
    assert .7 < curb[-1][0] < .8
    assert abs(stairs[19][1]-1.21)<.01 and abs(stairs[59][1]-1.51)<.01
    assert abs(stairs[79][1]-1.01)<.01 and stairs[86][0]<6.3
    assert stairs[101][4]==1 and stairs[-1][4]==0 and stairs[-1][3]==.75
    print("271 controller frames passed on native")
    Path(sys.argv[2]).write_text(json.dumps(cases,allow_nan=False))
    lib.slide_trace.argtypes = [c.c_void_p,c.c_size_t]
    trace = (c.c_float*26880)()
    assert not lib.slide_trace(trace,len(trace)-1)
    assert lib.slide_trace(trace,len(trace)) == 8960
    maximum = 0
    for sample in range(8960):
        frame, actor = divmod(sample,128)
        row, column = divmod(actor,16)
        x,y,z = trace[3*sample:3*sample+3]
        error = max(abs(x-(column-8+.03*(frame+1))),abs(y-1.01),abs(z-row*2))
        assert error < .00005, (frame,actor,x,y,z)
        maximum = max(maximum,error)
    Path(sys.argv[2]).with_name("slide.bin").write_bytes(bytes(trace))
    print(f"8960 supported positions, maximum coordinate error {maximum:.9f} m")
