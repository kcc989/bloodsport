"""Compare native and WASM Detour links, continuous shape casts and motion."""
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
from statistics import median
from threading import Thread
from time import perf_counter
from playwright.sync_api import sync_playwright

folder = Path(__file__).resolve().parents[2] / "target/lockgate"
run = c.CDLL(str(folder / "run.so")).lockgate_connector
run.argtypes = [c.c_uint32, c.c_float, c.c_float, c.c_void_p, c.c_size_t,
                c.c_uint32, c.c_uint32, c.c_void_p, c.c_size_t]
run.restype = c.c_bool
repeat = 1000


def native(r, h, via, force):
    points = (c.c_float * len(via))(*via)
    stats = (c.c_float * 12)()
    times = []
    for _ in range(5):
        start = perf_counter()
        assert run(0, r, h, points, len(via), force, repeat, stats, 12)
        times.append((perf_counter() - start) * 1000)
    return list(stats), median(times)


def verify(stats, blocked, force, retry):
    assert stats[:5] == [71, 13, .125, 17, .125]
    segment, travel, casts, ticks, side, beam, ack = stats[5:]
    if retry:
        assert segment == 2 and .5 < travel < .7 and casts == repeat*5
        assert ticks == 150 and not side and not beam and ack == 1
    elif not blocked:
        assert [segment, travel, casts, ticks, side, beam, ack] == [0, 0, repeat*3, 150, 0, 0, 1]
    else:
        assert segment == 2 and .5 < travel < .7 and casts == repeat*2 and not ack
        if force:
            assert ticks == 100 and (side > 0) == (blocked == "side")
            assert (beam > 0) == (blocked == "beam")
        else:
            assert ticks == side == beam == 0


handler = partial(SimpleHTTPRequestHandler, directory=folder)
with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever, daemon=True).start()
    browser = runner.chromium.launch(executable_path=shutil.which("chromium"))
    page = browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
    page.evaluate("""async () => {
      const {create}=await import("./engine.mjs");
      const engine=await create();
      const {api,key,alloc}=engine, ptr=alloc(12), out=alloc(12);
      window.release=engine.close;
      window.testLink=([r,h,via,force,repeat])=>{
        new Float32Array(api.memory.buffer,ptr,via.length).set(via);
        const times=[];
        for(let i=0;i<5;i++){
          const start=performance.now();
          if(!api.lockgate_connector(key,r,h,ptr,via.length,force,repeat,out,12))throw Error("connector");
          times.push(performance.now()-start);
        }
        return [[...new Float32Array(api.memory.buffer,out,12)],times.sort((a,b)=>a-b)[2]];
      };
    }""")
    for radius, height, y, obstruction in [
            (.2, 1.4, .125, None), (.2, 1.4, .6, "beam"),
            (.2, 2.1, .125, "beam"), (.55, 1.4, .125, "side")]:
        # Cancel on hit, try a different trajectory on a fresh journey, then
        # deliberately drive the rejected path to test actual contact.
        for z, force in ([(5, 0), (7.2, 0), (5, 1)] if obstruction else [(5, 0)]):
            via = [14, y, 5, 16, y, 5]
            if z != 5:
                via += [14, y, z, 16, y, z]
            ref, ms = native(radius, height, via, force)
            web, web_ms = page.evaluate("args=>testLink(args)", [radius, height, via, force, repeat])
            for stats in (ref, web):
                verify(stats, obstruction, force, z != 5)
            assert all(abs(a-b) < 1e-4 for a,b in zip(ref, web, strict=True)), (ref, web)
            print(radius, height, y, z, force, ref, "native/web ms", round(ms, 2), round(web_ms, 2))
    page.evaluate("()=>release()")
    browser.close()
    server.shutdown()
