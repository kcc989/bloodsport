"""Compare native and WASM recovery with a blocked retreat."""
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
run = c.CDLL(str(folder / "run.so")).lockgate_retreat
run.argtypes = [c.c_uint32]*5 + [c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t]
run.restype = c.c_bool


def native(args):
    *config, offsets = args
    choices = (c.c_float * len(offsets))(*offsets)
    stats = (c.c_float * 14)()
    times = []
    reference = None
    for _ in range(5):
        start = perf_counter()
        assert run(0, *config, choices, len(choices), stats, 14)
        times.append((perf_counter()-start)*1000)
        if reference is None:
            reference = list(stats)
        assert list(stats) == reference
    return reference, median(times)


def verify(args, stats, expected):
    coverage, budget, walls, force, offsets = args
    status, casts, blocked, x, z, rear, ticks, floor, selected, hit, plans, dv, side, ack = stats
    assert (status, casts, blocked, selected) == expected
    assert casts <= budget and abs(rear-5) < .001 and floor == ticks and dv <= .1001
    if force:
        assert hit and not plans and not ack and 40 < ticks < 100
    elif status == 1:
        assert plans == ack == 1 and not hit and ticks == 482
        assert abs(x-17) < .005 and abs(z-5) < .005
        assert abs(side-abs(offsets[int(selected)-1])) < .001
    else:
        assert ticks == 40 and abs(x-14.18) < .001 and abs(z-5) < .001
        assert not (hit or plans or ack or side)


handler = partial(SimpleHTTPRequestHandler, directory=folder)
with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever, daemon=True).start()
    browser = runner.chromium.launch(executable_path=shutil.which("chromium"))
    page = browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
    page.evaluate("""async () => {
      const {create}=await import("./engine.mjs");
      const engine=await create();
      const {api,key,alloc}=engine, out=alloc(14), ptr=alloc(8);
      window.release=engine.close;
      window.cross=([coverage,budget,walls,force,offsets])=>{
        const times=[];
        let reference;
        new Float32Array(api.memory.buffer,ptr,8).set(offsets);
        for(let i=0;i<5;i++){
          const start=performance.now();
          if(!api.lockgate_retreat(key,coverage,budget,walls,force,ptr,offsets.length,out,14))
            throw Error("retreat");
          times.push(performance.now()-start);
          const stats=new Float32Array(api.memory.buffer,out,14);
          reference??=[...stats];
          if(stats.some((v,j)=>v!==reference[j]))throw Error("unstable replay");
        }
        return [reference,times.sort((a,b)=>a-b)[2]];
      };
    }""")
    standard = [0,-1,1]
    # Expected result, cast count, blocked candidates, selected slot (1-based).
    for args, expected in [
        ([180,9,0,0,standard], (1,4,1,2)),
        ([180,9,1,0,standard], (1,6,2,3)),
        ([180,9,2,0,[0,1,-.8]], (1,6,2,3)),
        ([180,3,0,0,[.8,-1,0]], (1,3,0,1)),
        ([180,9,3,0,standard], (2,5,3,0)),
        ([180,9,0,0,[0]], (2,1,1,0)),
        ([60,9,0,0,standard], (3,1,1,0)),
        ([59,9,0,0,standard], (3,0,0,0)),
        ([180,3,0,0,standard], (4,1,1,0)),
        ([180,0,0,0,standard], (4,0,0,0)),
        ([180,1,0,1,[0]], (2,1,1,0)),
    ]:
        ref, ms = native(args)
        web, web_ms = page.evaluate("args=>cross(args)", args)
        for result in (ref, web):
            verify(args, result, expected)
        assert all(abs(a-b)<.001 for a,b in zip(ref, web, strict=True)), (ref, web)
        print(args, [round(x,5) for x in ref], "ms", round(ms,3), round(web_ms,3), flush=True)
    page.evaluate("()=>release()")
    browser.close()
    server.shutdown()
