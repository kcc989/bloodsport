"""Check the full 12-tick window domain against geometry and the browser."""
import ctypes as c
import functools
import http.server
import os
from pathlib import Path
import threading

lib = c.CDLL(str(Path("scan.so").resolve()))
lib.scan_trace.argtypes = [c.c_uint32]*3+[c.c_void_p,c.c_size_t]
out = (c.c_float*60)()
assert lib.scan_trace(4,0,0,out,60)==-1 and lib.scan_trace(0,0,0,out,59)==-1
raw = bytearray()
for mode in range(4):
    for start in range(13):
        for width in range(13):
            n = lib.scan_trace(mode,start,width,out,60)
            keys = set()
            for tick in range(12):
                x,y,active,key,point = out[tick*5:tick*5+5]
                assert x==.25+min(tick,12-tick) and y==.25+min(tick+1,11-tick)
                assert active==(start<=tick<start+width)
                expected = 0
                for i,plane in enumerate((1,2,4,5)):
                    rate = (.055 if i<2 else -.075) if mode==3 else 0
                    plane += rate*(x-.25)
                    velocity = (y-x)*rate
                    if active and min(x,y-velocity)<plane<max(x,y-velocity) and (mode!=2 or y<x):
                        label = (i//2 if mode==1 else i)+1
                        if label not in keys:
                            keys.add(label)
                            expected = label
                            direction = y-x
                            fraction = (plane-x-.11*direction)/(direction-velocity)
                            assert 0<fraction<1
                            assert abs(point-(plane+fraction*velocity-.01*direction))<.001
                assert key==expected and (key or point==0)
            assert n==len(keys)
            raw.extend(bytes(out))
print("676 native scans matched analytic crossing order and surface points")
if not Path("web").is_dir():
    raise SystemExit(0)
from playwright.sync_api import sync_playwright

Path("web/reference.bin").write_bytes(raw)
handler = functools.partial(http.server.SimpleHTTPRequestHandler,directory="web")
with http.server.ThreadingHTTPServer(("127.0.0.1",0),handler) as server:
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page=browser.new_page()
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{server.server_port}/?test")
            page.wait_for_function("document.body.dataset.count==='676'")
            assert page.inner_text("#total")=="4"
            page.locator("#mode").select_option("3")
            assert page.inner_text("#total")=="4" and "1.03 m" in page.inner_text("#status")
            page.locator("#mode").select_option("1")
            assert page.inner_text("#total")=="2"
            page.locator("#mode").select_option("2")
            page.locator("#width").fill("6")
            assert page.inner_text("#total")=="0"
            page.locator("#start").fill("6")
            assert page.inner_text("#total")=="4"
            page.locator("#tick").fill("11")
            assert "key 1" in page.inner_text("#status")
            assert not errors, errors
            print("676 Chromium traces matched native within 1e-5, controls passed")
            browser.close()
    finally:
        server.shutdown()
