"""Native inspection: python3 corner.py [side_speed proposal_scale]."""
import ctypes as c
import json
import math
from pathlib import Path
import sys

sample = c.CDLL(str(Path(__file__).with_name("motion.so").resolve())).corner_sample
sample.argtypes = [c.c_float, c.c_float, c.c_void_p, c.c_size_t]
sample.restype = c.c_uint


def capture(speed, scale):
    row = (c.c_float * 59)()
    if not sample(speed, scale, row, len(row)):
        raise ValueError("Expected side speed 0..2 m/s and scale 0..1")
    return list(row)


def energy(v):
    return sum(x*x for x in v)/2


def report(speed, scale):
    row = capture(speed, scale)
    for i, name in enumerate(("A", "B", "C")):
        k = 9*i
        print(name, "normal", row[k:k+3], "velocity", row[k+3:k+6], "point", row[k+6:k+9])
    print(int(row[34]), "hits, displacement", row[35:38])
    for name, k in zip(("input", "joint projection", "ABC", "CBA", "BCA", "ACB", "CAB", "BAC"),
                       (27, 30, 38, 41, 44, 47, 50, 53)):
        print(name, row[k:k+3], energy(row[k:k+3]), "J/kg")


if len(sys.argv) == 2:
    cases = []
    for i in range(9):
        for j in range(9):
            speed, scale = i/4, j/8
            r = capture(speed, scale)
            assert r == capture(speed, scale) and all(map(math.isfinite, r))
            assert math.dist(r[30:33], [speed, speed/4, speed*.75]) < .0002
            assert math.dist(r[30:33], r[56:59]) < .00001 and r[33] < .00001
            assert math.dist(r[35:38], [-.5, -.5, -1]) < .001 and r[34] >= 3
            if not speed:
                assert energy(r[30:33]) <= energy(r[27:30])
                if scale == 1:
                    assert r[38] < -3.83 and math.dist(r[38:41], r[41:44]) > 4
            if speed == 2 and not scale:
                assert abs(energy(r[30:33])-3.25) < .001
            cases.append([speed, scale, r])
    Path(sys.argv[1]).write_text(json.dumps(cases, allow_nan=False))
    print("81 native corner cases, max inward", max(r[33] for _, _, r in cases))
elif len(sys.argv) == 1:
    report(0, 1)
else:
    report(float(sys.argv[1]), float(sys.argv[2]))
