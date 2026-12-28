"""Compare identical offline motion inputs between native Blood and Chromium."""
import ctypes as c
from pathlib import Path
from statistics import median
from time import perf_counter

lib = c.CDLL(str(Path("lock.so").resolve()))
call = lib.lock_trace
call.argtypes = [c.c_void_p,c.c_size_t,c.c_uint,c.c_uint,c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t]
call.restype = c.c_uint
models = [("CesiumMan",3273),("RiggedFigure",370)]
for i,(name,n) in enumerate(models*4):
    source = Path("web",name+".glb").read_bytes()
    size = 200 if i < 2 else 240
    trace = (c.c_float*size)()
    draw = (c.c_float*(n*16))()
    ids = (c.c_uint*65536)()
    def run(repeats, display):
        return call(source,len(source),i,repeats,trace,size,draw,n*2 if display else 0,ids,65536)
    count = run(1,True)
    assert count > 0
    print(name,"peak", [max(trace[j:200:10]) for j in range(4)], "last",list(trace[-10:]), flush=True)
    Path("web",name+(".ref" if i<2 else "-terrain.ref" if i<4 else "-transfer.ref" if i<6 else "-split.ref")).write_bytes(bytes(trace)+bytes(draw)+bytes(ids)[:count*4])
    durations = []
    for _ in range(7):
        start = perf_counter()
        assert run(20,False) == count
        durations.append((perf_counter()-start)*1000000/400)
    print(name,"native us/tick",median(durations), flush=True)

from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from functools import partial
from threading import Thread
from io import BytesIO
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright
import sys

out = Path(sys.argv[1])
out.mkdir(parents=True,exist_ok=True)
with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory="web")) as server, sync_playwright() as p:
    Thread(target=server.serve_forever, daemon=True).start()
    browser = p.chromium.launch(executable_path="/usr/bin/chromium",args=[
        "--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader",
        "--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    for i,(name,n) in enumerate(models*4):
        page = browser.new_page(viewport={"width":1120,"height":838 if i>=4 else 738})
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        metrics = page.evaluate("async args => (await import('./compare.js')).compare(...args)",[name,n,i])
        print(name,browser.version,metrics,flush=True)
        assert metrics["maxError"] < 0.0001
        assert metrics["unlocked"] > 0.01
        if i < 4:
            assert metrics["drift"] < 0.00001
        else:
            assert 0.04 < metrics["drift"] < metrics["unlocked"]
            assert abs(metrics["drop"]-0.04) < 0.00001
        if i < 2:
            assert metrics["length"] < 0.00001 and metrics["socket"] < 0.00001
        else:
            assert metrics["axis"] < 0.00001 and 0 < metrics["drop"] < 0.3
        shots = []
        for canvas in page.locator("canvas").all():
            shot = Image.open(BytesIO(canvas.screenshot())).convert("RGB")
            assert sum(g > 85 and g > 1.4*r for r,g,b in shot.get_flattened_data()) > 5000
            shots.append(shot)
        changed = sum(max(rgb)>16 for rgb in ImageChops.difference(*shots).get_flattened_data())
        assert changed > 150,changed
        print(name,"changed pixels",changed)
        page.screenshot(path=out/(name+(".png" if i<2 else "-terrain.png" if i<4 else "-transfer.png" if i<6 else "-split.png")))
        page.evaluate("release()")
        page.close()
    browser.close()
    server.shutdown()
