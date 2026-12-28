"""Measure congestion, sampled clearance and progress for a shared intersection."""
from math import hypot
from time import perf_counter_ns
import ctypes as c


def report(trace):
    nearest = wall = 100
    peak = hits = 0
    for frame in range(480):
        row = trace[frame*33:frame*33+33]
        hits += row[32]
        peak = max(peak, sum(hypot(x,z) < 2.5 for x,z in zip(row[:32:2],row[1:32:2])))
        for i in range(0, 32, 2):
            x,z = row[i:i+2]
            if 30 <= frame < 130:
                wall = min(wall, hypot(max(0,abs(x)-0.85),max(0,abs(z)-0.85))-0.24)
            for j in range(i+2, 32, 2):
                nearest = min(nearest, hypot(x-row[j], z-row[j+1])-0.48)
    remaining = []
    for i in range(16):
        sign = 1 if i%2 == 0 else -1
        x,z = (7-i//4)*sign, 0.12*sign
        if i%4 >= 2:
            x,z = -z,x
        remaining.append(hypot(row[2*i]-x,row[2*i+1]-z))
    print("arrived", sum(d < 0.15 for d in remaining), "worst remaining", max(remaining),
          "min pair gap", nearest, "min obstacle gap", wall, "peak near center", peak,
          "projections", hits)
    return nearest, wall, peak, hits, max(remaining)


def check(trace, response):
    nearest, wall, peak, hits, worst = report(trace)
    assert peak >= 12 and worst < 0.15
    if response:
        assert nearest >= 0 and wall >= 0 and hits > 0
    else:
        assert hits == 0


def run(native):
    native.bs_cross.argtypes = [c.POINTER(c.c_float), c.c_size_t, c.c_uint32]
    native.bs_cross.restype = c.c_bool
    data = (c.c_float * (480*33))()
    history = []
    for response in [0, 1]:
        start = perf_counter_ns()
        assert native.bs_cross(data, len(data), response)
        print("response", response, "native mean step ns", (perf_counter_ns()-start)/480)
        check(data, response)
        history.append(list(data))
    return history
