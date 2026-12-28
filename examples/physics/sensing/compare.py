"""Check the full 12-tick window domain against geometry and the browser."""
import ctypes as c
import functools
from fractions import Fraction
import http.server
import os
from pathlib import Path
import threading
import time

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
# Profile the application entry point with live worlds. Independently
# compute the first hit for every key by solving the relative motion.
@functools.lru_cache(maxsize=None)
def oracle(n, dense, divisor):
    expected = []
    seen = set()
    candidates = ((0 if dense==2 else Fraction(6+i%53,72+i%7),i)
                  for i in range(0,n,1 if dense else 8))
    for f,i in sorted(candidates):
        if i//divisor not in seen:
            expected.append((i,float(f),0 if dense==2 else float(8*f+Fraction(1,8))))
            seen.add(i//divisor)
    return expected

def verify(n, dense, divisor, values):
    expected = oracle(n,dense,divisor)
    assert len(values)==4*len(expected)
    # Rounding decides the order of hits at the same fraction.
    first = {index//divisor:(f,x) for index,f,x in expected}
    before = 0
    for j in range(len(expected)):
        k,t,p,left = values[4*j:4*j+4]
        k = int(k)
        f,x = first.pop(k//divisor)
        own = 0 if dense==2 else (6+k%53)/(72+k%7)
        assert t>=before and abs(own-f)<1e-5 and abs(t-f)<1e-5 and abs(p-x)<1e-4, (n,divisor,j,k,f,t,p,x)
        assert abs(left-8*(1-f))<1e-4
        before = t

def report(host,n,samples):
    ms = sorted(samples)
    print(f"{host} {n} targets, 31 samples p50 {ms[15]:.3f} p95 {ms[29]:.3f} ms")

lib.field_scan.argtypes=[c.c_uint64,c.c_uint32,c.c_uint32,c.c_void_p,c.c_size_t]
profiles=[(h,d,n) for h,d in [(1,0),(0,1),(1,1),(1,2)] for n in (50,500,4096)]
packet=(c.c_float*16384)()
assert lib.gate_check()==1
assert lib.field_open(4097,0)==0
lib.field_open.restype=c.c_uint64
lib.field_close.argtypes=[c.c_uint64]
for indexed,dense,n in profiles:
    world=lib.field_open(n,dense)
    assert world
    assert lib.field_scan(world,indexed,1,packet,1)==-1
    ms=[]
    for i in range(37):
        divisor=32 if i==0 else 1
        loops={50:32,500:4,4096:1}[n]
        start=time.perf_counter_ns()
        for _ in range(loops):
            count=lib.field_scan(world,indexed,divisor,packet,len(packet))
        elapsed=(time.perf_counter_ns()-start)/1e6/loops
        assert count>=0
        verify(n,dense,divisor,packet[:count*4])
        if i>=6:
            ms.append(elapsed)
    assert lib.field_close(world)==1 and lib.field_scan(world,indexed,1,packet,len(packet))==-1
    report(f"native dense={dense} indexed={indexed}",n,ms)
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
            for indexed,dense,n in profiles:
                results=page.evaluate("args=>window.profileField(...args)",[n,dense,indexed])
                for i,values in enumerate(results["rows"]):
                    verify(n,dense,32 if i==0 else 1,values)
                report(f"Chromium dense={dense} indexed={indexed}",n,results["ms"])
            assert not errors, errors
            print("676 Chromium traces matched native within 1e-5, controls passed")
            browser.close()
    finally:
        server.shutdown()
