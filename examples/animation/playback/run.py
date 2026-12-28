"""Compare retained native and WASM samples with litTarget's computed frame stream."""
import ctypes as c
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from statistics import median
import sys
from threading import Thread
from time import perf_counter_ns

web = Path("web")
serve = sys.argv[2:] == ["--serve"]
if not serve:
    lib = c.CDLL("./rig.so")
    span = [c.c_void_p, c.c_size_t]
    lib.live_open.argtypes = span
    lib.live_open.restype = c.c_uint64
    lib.live_sample.argtypes = [c.c_uint64]+span*5
    lib.live_sample.restype = c.c_uint
    lib.live_close.argtypes = [c.c_uint64]
    lib.live_close.restype = None
    raw = (web/"frames.glb").read_bytes()
    key = lib.live_open(raw, len(raw))
    assert key and not lib.live_open(raw, 42)
    native = sys.argv[2:]==["--native"]
    if native:
        from compute import native_compute
        compare, close = native_compute(lib,raw)
    for count in (1, 10, 50):
        times = (c.c_float*count)()
        slots = (c.c_uint*count)(*range(count))
        joints = (c.c_float*(count*41*12))()
        weights = (c.c_float*(count*2))()
        cpu = (c.c_float*(count*3716*12))()
        def sample(rows, full):
            return lib.live_sample(key, times, rows, slots, count, joints, count*41,
                                   weights, count*2, cpu, len(cpu) if full else 0)
        slots[0] = count
        assert not sample(count, False)
        slots[0] = 0
        times[0] = float("nan")
        assert not sample(count, False)
        for rows, full in [(count, True), (count, False), (1, False)]:
            for i in range(count):
                slots[i] = i % rows
            costs = []
            for frame in range(25):
                for i in range(rows):
                    times[i] = (.0371+frame*.0193+i*.137)%0.8
                start = perf_counter_ns()
                assert sample(rows, full)
                if frame >= 5:
                    costs.append((perf_counter_ns()-start)/1e6)
            print("native ms", count, rows, full, median(costs), sorted(costs)[18], flush=True)
            if full:
                if native: compare(count,joints,weights,cpu)
                (web/f"{count}.ref").write_bytes(bytes(cpu))
            elif rows == 1:
                assert list(weights) == list(weights[:2])*count
    if native: close()
    lib.live_close(key)
    assert not sample(1, False)

class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cross-Origin-Opener-Policy","same-origin")
        self.send_header("Cross-Origin-Embedder-Policy","require-corp")
        super().end_headers()

with ThreadingHTTPServer(("127.0.0.1",8031 if serve else 0),partial(Handler,directory=web)) as server:
    if serve:
        print("http://127.0.0.1:8031/", flush=True)
        server.serve_forever()
    from playwright.sync_api import sync_playwright
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/chromium",args=[
            "--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader",
            "--use-angle=swiftshader","--enable-unsafe-swiftshader"])
        page = browser.new_page(viewport={"width":1080,"height":810})
        page.on("console",lambda m:print(m.text,flush=True))
        page.on("pageerror",lambda e:print(e,flush=True))
        page.goto(f"http://127.0.0.1:{server.server_port}/?test")
        page.wait_for_function("window.done || window.failed",timeout=120000)
        assert page.evaluate("window.done")
        page.screenshot(path=sys.argv[1])
        page.locator("select").select_option("10")
        page.locator("[type=checkbox]").check()
        page.click("button")
        page.wait_for_function("window.updates>=6")
        page.click("button")
        assert "1 pose " in page.locator("output").inner_text()
        page.evaluate("window.release()")
        browser.close()
    server.shutdown()
