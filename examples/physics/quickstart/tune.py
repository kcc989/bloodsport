"""Run the tuning profiles against the native library and optional browser UI."""
import ctypes as c
import math
import os
from pathlib import Path
import sys

# kg, inertia, impulse, ground acceleration, air acceleration, brake, slope
profiles = {
    "base": (2, .25, 4, 12, 1, 6, 10),
    "mass": (4, .25, 4, 12, 1, 6, 10),
    "spin": (2, 1, 4, 12, 1, 6, 10),
    "push": (2, .25, 6, 12, 1, 6, 10),
    "ground": (2, .25, 4, 6, 1, 6, 10),
    "air": (2, .25, 4, 12, 5, 6, 10),
    "brake": (2, .25, 4, 12, 1, 12, 10),
    "flat": (2, .25, 4, 12, 1, 6, 0),
}
rates = (30, 60, 120)


def measure(hz, name, rows):
    kg, inertia, push, *_ = profiles[name]
    last = rows[-1]
    hit = hz // 2
    assert all(math.isfinite(x) for row in rows for x in row)
    assert abs(last[9]-kg) < .0001 and abs(last[10]-inertia) < .0001
    assert abs(last[4]+2.5*push/kg) < .0002
    assert abs(last[5]+push/kg) < .0001 and abs(last[6]-.25*push/inertia) < .0001
    assert rows[hit-1][3] and not rows[hit][3] and last[11]
    landing = next(i for i in range(hit, 2*hz) if rows[i][3])
    recovery = next(i for i in range(hit, 2*hz) if rows[i][2] >= 2.75)
    travel = last[0]-rows[2*hz-1][0]
    assert .25 < travel < .8
    print(f"{hz:3} {name:7} {(landing+1-hit)/hz:.3f} {(recovery+1-hit)/hz:.3f} "
          f"{travel:.3f} {last[0]:.3f} {last[4]:.3f} {last[6]:.3f}")
    return landing, recovery, travel


def native():
    app = c.CDLL("./workshop.so")
    app.workshop_tune.argtypes = [c.c_uint32]+[c.c_float]*7+[c.c_void_p, c.c_size_t]
    app.blood_thread_leave.restype = None
    traces = {}
    if app.blood_thread_enter() != 0:
        raise RuntimeError("native initialization")
    try:
        print(" Hz profile land  regain brake finalX sphereX spin")
        for hz in rates:
            metrics = {}
            for name, args in profiles.items():
                def simulate():
                    data = (c.c_float * (hz*36))()
                    assert app.workshop_tune(hz, *args, data, len(data)) == hz*3
                    return [data[i:i+12] for i in range(0, len(data), 12)]
                trace = simulate()
                assert trace == simulate()
                traces[hz, name] = trace
                metrics[name] = measure(hz, name, trace)
            assert metrics["air"][1] < metrics["base"][1] < metrics["push"][1]
            assert metrics["brake"][2] < metrics["base"][2]
            assert metrics["flat"][0] > metrics["base"][0]
            assert traces[hz,"ground"][hz//2-1][0] < traces[hz,"base"][hz//2-1][0]
    finally:
        app.blood_thread_leave()
    return traces


def browser(reference):
    from playwright.sync_api import sync_playwright

    def serve(route):
        name = route.request.url.removeprefix("https://workshop.test/")
        if name in ("tune.html", "tune.mjs", "solver.wasm", "workshop.wasm"):
            mime = {"html":"text/html", "mjs":"text/javascript", "wasm":"application/wasm"}
            route.fulfill(body=Path(name).read_bytes(), content_type=mime[name.split(".")[-1]])
        else:
            route.abort()

    with sync_playwright() as pw:
        host = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = host.new_page(viewport={"width":1120, "height":850})
        page.route("**/*", serve)
        page.goto("https://workshop.test/tune.html")
        page.wait_for_function("typeof window.tuningTrace === 'function'")
        page.locator("#play").click()
        maximum = 0
        samples = 0
        for (hz, name), expected in reference.items():
            keys = ("rate","kg","inertia","push","ground","air","brake","grade")
            for key, value in zip(keys, (hz,*profiles[name]), strict=True):
                control = page.locator("#"+key)
                if control.input_value() != str(value):
                    control.select_option(str(value))
            actual = page.evaluate("tuningTrace()")
            page.locator("#rate").dispatch_event("change")
            assert actual == page.evaluate("tuningTrace()")
            diff = max(abs(x-y) for a,b in zip(actual,expected,strict=True)
                       for x,y in zip(a,b,strict=True))
            assert diff == 0, (hz, name, diff)
            maximum = max(maximum, diff)
            samples += hz*36
            if hz == 60 and name == "air":
                page.locator("#time").fill("68")
                page.screenshot(path="tuning.png")
        print("Native / Chromium maximum absolute difference", maximum, "over", samples)
        host.close()


reference = native()
if "--web" in sys.argv:
    browser(reference)
