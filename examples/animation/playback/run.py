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
    lib.live_sample.argtypes = [c.c_uint64,c.c_uint]+span*5
    lib.live_sample.restype = c.c_uint
    lib.live_close.argtypes = [c.c_uint64]
    lib.live_close.restype = None
    raw = (web/"frames.glb").read_bytes()
    lib.live_inputs.argtypes = [c.c_uint64]+span*4
    lib.live_inputs.restype = c.c_uint
    lib.rig_morph.argtypes = span+[c.c_uint]+span*6
    lib.rig_morph.restype = c.c_uint
    bind = (c.c_ubyte*(3716*48))()
    poses = (c.c_ubyte*(120*41*48))()
    indices = (c.c_uint*12450)()
    counts = (c.c_uint*4)()
    offsets = (c.c_float*(3716*25))()
    curves = (c.c_float*240)()
    def init(old):
        start = perf_counter_ns()
        if old:
            assert lib.rig_morph(raw,len(raw),50,bind,3716,poses,120*41,indices,12450,
                                 counts,4,offsets,len(offsets),curves,240)
        key = lib.live_open(raw, len(raw))
        assert key
        if not old:
            assert lib.live_inputs(key,bind,3716,indices,12450,counts,4,offsets,len(offsets))
        return key, (perf_counter_ns()-start)/1e6
    startup = [[],[]]
    for i in range(11):
        for old in (i%2,1-i%2):
            key, elapsed = init(old)
            if i: startup[old].append(elapsed)
            if i==0:
                data = bytes(bind)+bytes(indices)+bytes(offsets)
                if old: assert data==expected
                else: expected=data
            lib.live_close(key)
    print("native setup ms single / legacy",*[median(x) for x in startup], "runs", counts[3], flush=True)
    key, _ = init(False)
    assert not lib.live_inputs(key,bind,3715,indices,12450,counts,4,offsets,len(offsets))
    assert key and not lib.live_open(raw, 42)
    native = sys.argv[2:]==["--native"]
    if native:
        from compute import native_compute
        compare, close = native_compute(bind,offsets)
    for count in (1, 10, 50):
        times = (c.c_float*count)()
        slots = (c.c_uint*count)(*range(count))
        joints = (c.c_float*(count*41*12))()
        weights = (c.c_float*(count*2))()
        cpu = (c.c_float*(count*3716*12))()
        def sample(rows, full, mode=1):
            return lib.live_sample(key, mode, times, rows, slots, count, joints, count*41,
                                   weights, count*2, cpu, len(cpu) if full else 0)
        slots[0] = count
        assert not sample(count, False)
        slots[0] = 0
        times[0] = float("nan")
        assert not sample(count, False)
        # Interleave the scalar and grouped paths on identical caller times.
        paired = [[],[]]
        for frame in range(65):
            for i in range(count): times[i] = (.0371+frame*.0193+i*.137)%0.8
            for mode in (frame%2,1-frame%2):
                start = perf_counter_ns()
                assert sample(count,True,mode) == 1
                if frame >= 5: paired[mode].append((perf_counter_ns()-start)/1e6)
                if mode == frame%2: baseline = bytes(cpu)
                else: assert baseline == bytes(cpu)
        print("native surface scalar / grouped", count, *[median(x) for x in paired],flush=True)
        assert sample(count,False,2)==1
        expected = bytes(joints)+bytes(weights)
        assert sample(count,False,2)==2
        assert bytes(joints)+bytes(weights)==expected
        if count>1:
            slots[0],slots[1] = 1,0
            assert sample(count,False,2)==2
            changed = bytes(joints)+bytes(weights)
            assert changed != expected and sample(count,False,1)==1
            assert changed == bytes(joints)+bytes(weights)
            slots[0],slots[1] = 0,1
            assert sample(count,False,2)==1
        times[0] = .123
        assert sample(count,False,2)==1
        times[0] = float("nan")
        assert not sample(count,False,2)
        times[0] = .123
        assert sample(count,False,2)==1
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
        page.evaluate("()=>{window.release();window.release()}")
        assert page.evaluate("window.released")
        page.route("**/frames.glb",lambda route:route.fulfill(body=b"bad"))
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        page.wait_for_function("window.failed && window.released")
        assert page.locator("output").inner_text() == "No live clip"
        print("Truncated input rejected and resources released")
        browser.close()
    server.shutdown()
