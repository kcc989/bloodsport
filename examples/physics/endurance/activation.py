"""Check idle, immediate command response and the following 64 solver steps."""
import argparse
import math
from pathlib import Path
from statistics import median
import struct
import sys

sys.dont_write_bytecode = True
from measure import native, browser


def counts(word):
    return [(word >> (6*i)) & 63 for i in range(4)] + [word >> 24]


def check(values):
    rows = list(struct.iter_unpack("<6I7fI2f", struct.pack("<6144I", *values)))
    assert all(math.isfinite(row[j]) for row in rows for j in (6,7,8,9,10,11,12,14,15))
    idle, start, end = rows[319], rows[320], rows[-1]
    assert all(row[2] == row[3] == 0 for row in rows[280:320])
    assert counts(start[2]) == [0,54,54,6,0]
    assert all(counts(row[3]) == [54,54,54,6,0] for row in rows[320:])
    assert all(rows[i][2] == rows[i-1][3] for i in range(1,384) if i != 320)
    assert start[6] > idle[6]+.001 and start[9] > idle[9]+.001
    assert start[10] > idle[10]+.001 and start[12] > .0001
    assert end[7] > idle[7]+.17 and end[11] > idle[11]+.02 and end[12] > .35
    # A contact point tells the separation at the start of the step.
    assert max(abs(a[14]-b[15]) for a,b in zip(rows[320:],rows[321:])) < .0001
    assert abs(end[14]) < .006
    times = [median(r[i] for r in rows[280:320])/8000 for i in (0,13)]
    times.extend([median(r[1] for r in rows[280:320])/1000,start[1]/1000,
                  median(r[1] for r in rows[321:])/1000])
    print("µs scalar / batch / idle / first / active", *[round(v,2) for v in times])
    print("First / final overlap mm", *[round(-r[14]*1000,4) for r in (start,end)],
          "events",sum(r[5] for r in rows[320:]),"active edges",end[4])
    return rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--web", action="store_true")
    args = cli.parse_args()
    folder = Path(__file__).resolve().parents[3]/"target/physics/endurance"
    for mode,label in enumerate(["default","two","eight"]):
        print(label)
        local = check(native(folder,384,mode,"activation_run"))
        if args.web:
            web = check(browser(folder,384,mode,"activation_run"))
            assert all(a[2:13]+a[14:]==b[2:13]+b[14:] for a,b in zip(local,web))
