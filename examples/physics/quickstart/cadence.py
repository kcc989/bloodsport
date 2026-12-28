"""Compare a saved pair under synthetic render schedules with a fixed solver tick."""
import argparse
from bisect import bisect_left
import ctypes as c
from itertools import accumulate
import json
import os
from pathlib import Path

from tune import read_pair

ROOT = Path(__file__).resolve().parent
CLOCK = 72000  # divisible by 1000, 30, 60, 120 and 144
# Application timestamps in ms for start moving, apply impulse, start braking.
COMMANDS = (17, 507, 2009)


def schedules():
    for fps in (30, 60, 144):
        step = CLOCK // fps
        yield str(fps), list(range(step, 3*CLOCK+1, step))
    yield "uneven", list(accumulate(ms*72 for ms in [7, 23, 11, 9, 50]*30))
    # Two 100 ms gaps straddle the pulse and brake.
    yield "stalls", [i*1200 for i in range(1,181) if not (30<=i<=34 or 120<=i<=124)]


def run(app, hz, args, times):
    stamps = (c.c_uint32 * len(times))(*times)
    out = (c.c_float * (39*hz))()
    if app.workshop_cadence(hz,*args,stamps,len(times),out,len(out)) != 3*hz:
        raise RuntimeError("Incomplete cadence")
    return [out[i:i+13] for i in range(0,len(out),13)]


def report(hz, name, rows, frames):
    # Test the actual output stamp against the first frame after each tick.
    for i, row in enumerate(rows):
        assert row[12] == frames[bisect_left(frames,(i+1)*CLOCK//hz)]
    drive, pulse, brake = [(ms*hz+999)//1000 for ms in COMMANDS]
    assert abs(rows[drive-1][0]) < .001 and rows[drive][2] > 0
    assert rows[pulse-1][5] == 0 and rows[pulse][5] < 0
    # Compare the poses actually selected for display. An uphill sample can
    # gain horizontal speed briefly even after the app requested braking.
    def first(start, predicate, event_ms):
        for stamp in frames:
            latest = stamp*hz//CLOCK - 1
            if latest >= start and predicate(rows[latest]):
                return stamp/72 - event_ms
        raise AssertionError("Response was never visible")

    moving = first(drive, lambda r:r[2]>0, COMMANDS[0])
    spinning = first(pulse, lambda r:r[6]>0, COMMANDS[1])
    slowing = first(brake, lambda r:r[2]<rows[brake-1][2], COMMANDS[2])
    landed = first(pulse, lambda r:r[3], COMMANDS[1])
    print(f"{name:8} {len(frames):4} {moving:7.2f} {spinning:7.2f} {slowing:7.2f} "
          f"{landed:8.2f} {rows[-1][0]:8.4f}")


def compare(path, page=None):
    hz, cases = read_pair(path)
    pair = json.loads(path.read_text())
    app = c.CDLL(str(ROOT/"workshop.so"))
    app.workshop_cadence.argtypes = ([c.c_uint32]+[c.c_float]*7+[c.c_void_p,c.c_size_t]*2)
    app.blood_thread_leave.restype = None
    if app.blood_thread_enter() != 0:
        raise RuntimeError("Native initialization")
    try:
        baseline = {}
        print(f"Current preset at {hz} Hz. Command to frame in ms, final X in m")
        print("cadence  count   drive   pulse   brake  landing  final X")
        for name, frames in schedules():
            times = [ms*72 for ms in COMMANDS] + frames
            traces = {key:run(app,hz,args,times) for key,args in cases.items()}
            physics = {key:[r[:12] for r in rows] for key,rows in traces.items()}
            if not baseline:
                baseline = physics
            assert physics == baseline
            report(hz,name,traces["current"],frames)
            if page:
                web = page.evaluate("""async args => {
                  const lab = await import("./tune.mjs");
                  return lab.paintCadence(...args);
                }""", [pair,times])
                assert web.pop("presented") == [stamp*hz//CLOCK for stamp in frames]
                assert web == traces
        print("All schedules matched every simulation tick for both presets.")
    finally:
        app.blood_thread_leave()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pair", type=Path, default=ROOT/"pair.json")
    parser.add_argument("--web", action="store_true")
    args = parser.parse_args()
    if not args.web:
        compare(args.pair)
    else:
        from playwright.sync_api import sync_playwright
        assets = ROOT/"web" if (ROOT/"web/tune.html").exists() else ROOT

        def serve(route):
            name = route.request.url.removeprefix("https://workshop.test/")
            if name not in ("tune.html","tune.mjs","solver.wasm","workshop.wasm"):
                return route.abort()
            mime = {"html":"text/html","mjs":"text/javascript","wasm":"application/wasm"}
            route.fulfill(body=(assets/name).read_bytes(),content_type=mime[name.split(".")[-1]])

        with sync_playwright() as pw:
            host = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = host.new_page()
            page.route("**/*",serve)
            page.goto("https://workshop.test/tune.html")
            compare(args.pair,page)
            host.close()
            print("Chromium canvas frame indices and WASM traces matched Linux.")
