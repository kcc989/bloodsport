"""Check the standalone Stride ABI, replay, anchor errors and both pose viewers."""
import ctypes as c
from functools import partial
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
from threading import Thread
from time import perf_counter_ns

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
SECTIONS = ["travel", "reversal", "turn", "jump", "overreach"]
TICKS = [16, 54, 118, 164, 232]


def native():
    lib = c.CDLL(str(ROOT / "libtrace.so"))
    assert lib.stride_abi() == 65536
    ptr = c.POINTER(c.c_float)
    lib.stride_motion.argtypes = [ptr, c.c_size_t]
    lib.stride_pose.argtypes = [ptr, c.c_size_t, ptr, c.c_size_t, c.c_uint32]
    motion, out = (c.c_float*1441)(), (c.c_float*9601)()
    motion[1440] = out[9600] = -42
    assert not lib.stride_motion(motion, 1439)
    assert not lib.stride_pose(motion, 1440, out, 9599, 0)
    assert not lib.stride_pose(motion, 1440, out, 9600, 3)
    traces, times = [], []
    for mode in (-1, 0, 1, 2):
        samples = []
        for i in range(26):
            start = perf_counter_ns()
            n = (lib.stride_motion(motion, 1440) if mode < 0 else
                 lib.stride_pose(motion, 1440, out, 9600, mode))
            elapsed = perf_counter_ns() - start
            assert n == 240 and motion[-1] == out[-1] == -42
            if i:
                samples.append(elapsed/240000)
            if not i:
                reference = bytes(motion if mode < 0 else out)
            assert bytes(motion if mode < 0 else out) == reference
        if mode >= 0:
            traces.append(out[:-1])
        times.append(samples)
    return traces, times


def summarize(traces):
    raw, solved, fixed = traces
    assert len(raw) == len(solved) == len(fixed) == 9600 and all(map(math.isfinite, raw+solved+fixed))
    # The jump begins at tick 150. Contacts are those from the start of a tick.
    assert [t for t in range(240) if not solved[t*40+17]] == list(range(151, 178))
    assert raw[16::20] == solved[16::20] and raw[18::20] == solved[18::20]
    assert raw[19::20] == solved[19::20] and raw[12::20] == solved[12::20]
    assert max(solved[16::40]) > 0.95 and solved[-4] < 0
    assert solved[0] < solved[20] and solved[143*40] > solved[143*40+20]
    assert solved[164*40+1] > 1.1
    report = {}
    for n, name in enumerate(SECTIONS):
        start = n*1920
        rows = range(start, start+1920, 20)
        planted = [i for i in rows if solved[i+12] == 1]
        assert planted and all(solved[i+17] for i in planted)
        for i in rows:
            for j in (i, i+3):
                assert abs(math.dist(solved[j:j+3], solved[j+3:j+6])-0.48) < 1e-5
            assert abs(solved[i+1]+solved[i+14]-raw[i+1]) < 1e-5
            if i >= 40 and solved[i+12] == solved[i-28] == 1:
                # Every uninterrupted anchor must keep its deck-local coordinates.
                assert abs((solved[i+9]-solved[i+16])-(solved[i-31]-solved[i-24])) < 1e-5
                assert solved[i+11] == solved[i-29]
        unreachable = [i for i in planted if solved[i+13] > 1e-5]
        assert bool(unreachable) == (name == "overreach")
        for i in planted:
            distance = math.dist(solved[i+6:i+9], solved[i+9:i+12])
            assert abs(distance-solved[i+13]) < 1e-5
        def drift(a):
            return max(math.hypot(a[i+6]-a[i+9], a[i+8]-a[i+11]) for i in planted)
        def root(i):
            return solved[i+18]-solved[i+16], solved[i+19]
        steps = [root(i)[0]-root(i-40)[0] for i in range(start+40, start+1920, 40)]
        if name == "reversal":
            assert min(steps) < -0.015 and max(steps) > 0.015
        assert drift(raw) > 0.1 and drift(fixed) > 0.05
        for i in planted:
            assert solved[i+9:i+13] == fixed[i+9:i+13] == raw[i+9:i+13]
        def slip(a):
            # Same leg, consecutive full-weight ticks. Subtract platform travel.
            return max(math.hypot((a[i+6]-a[i-34])-(a[i+16]-a[i-24]), a[i+8]-a[i-32])
                       for i in planted if i >= start+40 and a[i-28] == 1)
        assert drift(solved) > 0.3 if unreachable else drift(solved) < 1e-5
        report[name] = dict(planted=len(planted), unreachable=len(unreachable),
            root_path_m=sum(math.dist(root(i), root(i-40)) for i in range(start+40, start+1920, 40)),
            fk_peak_m=drift(raw), ik_peak_m=drift(solved), fixed_peak_m=drift(fixed),
            fk_step_m=slip(raw), ik_step_m=slip(solved), fixed_step_m=slip(fixed),
            peak_drop_m=max(solved[i+14] for i in rows),
            peak_shortfall_m=max(solved[i+13] for i in planted),
            penetration_m=max(0, -min(solved[i+7] for i in rows)))
    return report


def draw_native(traces, tick):
    image = Image.new("RGB", (880, 400), "#142638")
    for side, trace in enumerate(traces[:2]):
        row = trace[40*tick:40*tick+40]
        panel = Image.new("RGB", (440, 400), "#142638")
        draw = ImageDraw.Draw(panel)
        def point(i):
            return (220+226*(row[i]-row[18]+0.43*(row[i+2]-row[19])),
                    320-226*(row[i+1]+0.16*(row[i+2]-row[19])))
        for j in range(-12, 13):
            u = 220+226*(0.5*j+row[16]-row[18])
            draw.line((u-120, 365, u+120, 275), "#35516a", 2)
        draw.line((0, 320, 440, 320), "#53768b", 2)
        draw.line([point(0), point(20)], "#cedae7", 10)
        for i in (0, 20):
            color = (("#b06741", "#ffb263"), ("#32897f", "#68e4c6"))[side][i//20]
            draw.line([point(i), point(i+3), point(i+6)], color, 13)
            for k in (i, i+3, i+6):
                x, y = point(k)
                draw.ellipse((x-9, y-9, x+9, y+9), color)
            if row[i+12] == 1:
                draw.line([point(i+6), point(i+9)], "#ff6767", 3)
                x, y = point(i+9)
                draw.ellipse((x-13, y-13, x+13, y+13), outline="white", width=2)
        image.paste(panel, (440*side, 0))
    return image


def verify_images(native_image, browser_image):
    # Compare the colored bone interiors while allowing different edge rasterizers.
    masks = []
    for image in (native_image, browser_image):
        mask = {i for i, (r,g,b) in enumerate(image.convert("RGB").get_flattened_data())
                if (r > 145 and g < 200 and b < 120) or (g > 115 and g > r+45 and g > b)}
        assert len(mask) > 5000
        masks.append(mask)
    return len(masks[0] & masks[1])/len(masks[0] | masks[1])


def bench(times):
    return {key: dict(median_us=sorted(batch)[12], p95_us=sorted(batch)[23])
            for key, batch in zip(["motion", "fk", "fk_with_ik", "fixed_world"], times)}


def main():
    lock = json.loads((ROOT/"sdk/sdk.lock.json").read_text())
    assert set(lock["packages"]) == {"physics", "bbox3d", "animation", "bloodshot"}
    assert not lock["hosts"]
    traces, times = native()
    result = dict(revision=lock["revision"], archive=lock["archive_sha256"],
                  native=bench(times), cases=summarize(traces), overlap={})
    handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT/"web"))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: (errors.append(str(e)), print(e)))
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        page.wait_for_function("!!window.stride", timeout=10000)
        web = page.evaluate("stride.run(25)")
        assert web["traces"] == page.evaluate("stride.traces")
        summarize(web["traces"])
        result["browser"] = browser.version
        result["wasm"] = bench(web["times"])
        result["max_delta"] = max(abs(a-b) for x,y in zip(traces,web["traces"]) for a,b in zip(x,y))
        assert result["max_delta"] < 1e-4
        for name, t in zip(SECTIONS, TICKS):
            page.select_option("select", label=name.title())
            assert page.input_value("input") == str(t)
            path = ROOT/f"{name}-web.png"
            page.locator("canvas").screenshot(path=path)
            img = draw_native(traces, t)
            img.save(ROOT/f"{name}-native.png")
            with Image.open(path) as capture:
                result["overlap"][name] = verify_images(img, capture)
            assert result["overlap"][name] > 0.78, result["overlap"]
        assert not errors, errors
        browser.close()
        server.shutdown()
    result["sha256"] = {f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest()
                        for f in ("libtrace.so", "web/app.wasm")}
    (ROOT/"report.json").write_text(json.dumps(result, indent=2)+"\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
