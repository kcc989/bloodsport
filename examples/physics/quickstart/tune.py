"""Run the tuning profiles against the native library and optional browser UI."""
import argparse
import csv
import ctypes as c
import json
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory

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


def measure(hz, name, rows, args):
    kg, inertia, push, *_ = args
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


def read_pair(path):
    pair = json.loads(path.read_text())
    if pair["version"] != 1 or pair["rate"] not in rates:
        raise ValueError("Expected a version 1 pair at 30, 60 or 120 Hz")
    limits = {"kg": (2,4), "inertia": (.25,1), "push": (4,6), "ground": (6,12),
              "air": (1,5), "brake": (6,12), "grade": (0,10)}
    cases = {}
    for key in ("reference", "current"):
        values = pair[key]
        for field, choices in limits.items():
            if type(values[field]) not in (float,int) or values[field] not in choices:
                raise ValueError(field)
        cases[key] = tuple(values[field] for field in limits)
    return int(pair["rate"]), cases


def export_csv(path, traces):
    fields = "x y vx supported sphere_x sphere_vx spin qz qw mass inertia held".split()
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["seconds"]+[key+"_"+f for _,key in traces for f in fields])
        hz = next(iter(traces))[0]
        for i, (base, current) in enumerate(zip(*traces.values(), strict=True)):
            writer.writerow([(i+1)/hz, *base, *current])


def native(pair=None):
    app = c.CDLL(str(Path(__file__).resolve().with_name("workshop.so")))
    app.workshop_tune.argtypes = [c.c_uint32]+[c.c_float]*7+[c.c_void_p, c.c_size_t]
    app.blood_thread_leave.restype = None
    traces = {}
    if app.blood_thread_enter() != 0:
        raise RuntimeError("native initialization")
    try:
        print(" Hz profile land  regain brake finalX sphereX spin")
        runs = [read_pair(pair)] if pair else [(hz,profiles) for hz in rates]
        for hz, cases in runs:
            metrics = {}
            for name, args in cases.items():
                def simulate():
                    data = (c.c_float * (hz*36))()
                    if app.workshop_tune(hz, *args, data, len(data)) != hz*3:
                        raise RuntimeError("Incomplete replay")
                    return [data[i:i+12] for i in range(0, len(data), 12)]
                trace = simulate()
                assert trace == simulate()
                traces[hz, name] = trace
                metrics[name] = measure(hz, name, trace, args)
            if pair:
                left, right = traces.values()
                peak = max(abs(a[0]-b[0]) for a,b in zip(left,right,strict=True))
                print(f"Impulse at 0.500 s, peak |ΔX| {peak:.3f} m, final ΔX {right[-1][0]-left[-1][0]:+.3f} m")
                continue
            assert metrics["air"][1] < metrics["base"][1] < metrics["push"][1]
            assert metrics["brake"][2] < metrics["base"][2]
            assert metrics["flat"][0] > metrics["base"][0]
            assert traces[hz,"ground"][hz//2-1][0] < traces[hz,"base"][hz//2-1][0]
    finally:
        app.blood_thread_leave()
    return traces


def pair_controls(page):
    # Make the example pair through the same controls a developer uses.
    sample = json.loads(Path("pair.json").read_text())
    page.locator("#rate").select_option(str(sample["rate"]))
    for name in ("reference", "current"):
        for key, value in sample[name].items():
            page.locator("#"+key).select_option(str(value))
        if name == "reference":
            page.locator("#pin").click()
    page.locator("#impact").click()
    assert page.locator("#time").input_value() == "30"
    page.locator("#land").click()
    assert page.locator("#clock").text_content() == "1.20 s"
    with TemporaryDirectory() as folder:
        saved = Path(folder)/"motion-pair.json"
        with page.expect_download() as download:
            page.locator("#save").click()
        download.value.save_as(saved)
        assert read_pair(saved) == read_pair(Path("pair.json"))
        expected = native(saved)
        export_csv(Path(folder)/"samples.csv", expected)
        with (Path(folder)/"samples.csv").open() as stream:
            samples = list(csv.DictReader(stream))
        assert len(samples) == 180 and float(samples[-1]["seconds"]) == 3.0
        for name in ("reference", "current"):
            assert [float(r[name+"_x"]) for r in samples] == [r[0] for r in expected[60,name]]
        page.reload()
        page.wait_for_function("typeof window.tuningTrace === 'function'")
        with page.expect_file_chooser() as chooser:
            page.locator("#load").click()
        chooser.value.set_files(saved)
        page.wait_for_function("document.getElementById('air').value === '5'")
        assert page.evaluate("referenceTrace()") == expected[60,"reference"]
        assert page.evaluate("tuningTrace()") == expected[60,"current"]
        page.locator("#time").fill("68")
        page.screenshot(path="pair.png")
        page.locator("#swap").click()
        assert page.evaluate("referenceTrace()") == expected[60,"current"]
        assert page.evaluate("tuningTrace()") == expected[60,"reference"]
        page.locator("#pin").click()
        assert page.evaluate("referenceTrace()") == page.evaluate("tuningTrace()")
        print("Saved pair matched native on reload, swap and pin")


def browser(reference):
    assets = Path("web") if Path("web/tune.html").exists() else Path(".")
    from playwright.sync_api import sync_playwright

    def serve(route):
        name = route.request.url.removeprefix("https://workshop.test/")
        if name in ("tune.html", "tune.mjs", "solver.wasm", "workshop.wasm"):
            mime = {"html":"text/html", "mjs":"text/javascript", "wasm":"application/wasm"}
            route.fulfill(body=(assets/name).read_bytes(), content_type=mime[name.split(".")[-1]])
        else:
            route.abort()

    with sync_playwright() as pw:
        host = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = host.new_page(viewport={"width":1120, "height":930})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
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
            if name == "base":
                page.locator("#impact").click()
                assert page.locator("#time").input_value() == str(hz//2)
                page.locator("#land").click()
                assert page.locator("#time").input_value() == str(next(
                    i for i in range(hz//2, 2*hz) if expected[i][3]))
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
        pair_controls(page)
        assert not errors, errors
        host.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pair", type=Path, help="Linux replay of a saved comparison")
    parser.add_argument("--csv", type=Path, help="aligned trajectory output for --pair")
    parser.add_argument("--web", action="store_true", help="run the browser regression in the build workspace")
    args = parser.parse_args()
    if args.csv and not args.pair:
        parser.error("--csv needs --pair")
    if args.pair and args.web:
        parser.error("Load saved pairs with Load pair in Chromium")
    reference = native(args.pair)
    if args.csv:
        export_csv(args.csv, reference)
    if args.web:
        browser(reference)
