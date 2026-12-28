"""Replay the same three caller-selected motion profiles from fresh worlds."""
import ctypes as c
import math
import os
from pathlib import Path
import sys

SCENARIOS = [(6, 0), (12, 0), (12, 1)]
TICKS, WIDTH = 240, 5
COUNT = TICKS * WIDTH


def native():
    app = c.CDLL("./workshop.so")
    app.blood_thread_leave.restype = None
    app.workshop_replay.argtypes = [c.c_float, c.c_uint32, c.c_void_p, c.c_size_t]
    rows = (c.c_float * COUNT)()
    traces = []
    assert app.blood_thread_enter() == 0
    try:
        for brake, stream in SCENARIOS:
            assert app.workshop_replay(brake, stream, rows, COUNT) == TICKS
            traces.append(list(rows))
    finally:
        app.blood_thread_leave()
    return traces


def browser():
    from playwright.sync_api import sync_playwright

    def serve(route):
        name = route.request.url.removeprefix("https://workshop.test/")
        if not name:
            route.fulfill(body="<html></html>", content_type="text/html")
        elif name in ("workshop.wasm", "solver.wasm"):
            route.fulfill(body=Path(name).read_bytes(), content_type="application/wasm")
        else:
            route.abort()

    with sync_playwright() as pw:
        chromium = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = chromium.new_page()
        page.route("**/*", serve)
        page.goto("https://workshop.test/")
        return page.evaluate("""async ([scenarios, count]) => {
            async function load(file, env = {}) {
                const {instance} = await WebAssembly.instantiateStreaming(fetch(file), {env});
                instance.exports.__wasm_call_ctors?.();
                return instance.exports;
            }
            const app = await load("workshop.wasm", await load("solver.wasm"));
            const ptr = app.blood_alloc(4 * count, 16);
            if (!ptr) throw Error("trace allocation");
            try {
                return scenarios.map(([brake, stream]) => {
                    if (app.workshop_replay(brake, stream, ptr, count) !== 240) throw Error("replay");
                    return Array.from(new Float32Array(app.memory.buffer, ptr, count));
                });
            } finally {
                app.blood_free(ptr, 4 * count);
            }
        }""", [SCENARIOS, COUNT])


def report(host, traces):
    for (brake, stream), trace in zip(SCENARIOS, traces, strict=True):
        assert len(trace) == COUNT and all(map(math.isfinite, trace))
        x, velocity, residual, angle, ground = (trace[i::WIDTH] for i in range(WIDTH))
        assert abs(velocity[59] - 3) < .001
        stopped = next(i for i in range(60, 90) if abs(velocity[i]) < .001)
        distance = x[stopped] - x[59]
        assert abs(distance - {6: .725, 12: .350}[brake]) < .001
        assert -.71 < min(angle) < -.3 and .3 < max(angle) < .71
        if stream:
            assert abs(x[179] - 5.14) < .002 and max(residual) > .001
            assert x[180] > x[179] and abs(velocity[239] - 3) < .001
        else:
            assert x[-1] > 10 and sum(ground) == TICKS
        print(f"{host}  brake {brake:2}  barrier {bool(stream)!s:5}  "
              f"stop {(stopped-59)/60:.3f} s / {distance:.3f} m  "
              f"hinge [{min(angle):.3f}, {max(angle):.3f}] rad  "
              f"walkable {int(sum(ground))}/240  final x {x[-1]:.3f} m")


expected = native()
report("Linux", expected)
if "--web" in sys.argv:
    web = browser()
    report("Chromium", web)
    difference = max(abs(a-b) for left, right in zip(expected, web)
                     for a, b in zip(left, right))
    print("Maximum absolute difference over 3,600 samples", difference)
    assert difference < .0001
