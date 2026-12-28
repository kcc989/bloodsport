"""Compare native and WASM mid-retreat motion changes."""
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
run = c.CDLL(str(folder / "run.so")).lockgate_divert
run.argtypes = [c.c_uint32, c.c_uint32, c.c_uint32, c.c_float, c.c_uint32, c.c_uint32, c.c_void_p, c.c_size_t]
run.restype = c.c_bool


def native(args):
    stats = (c.c_float * 22)()
    times = []
    reference = None
    for _ in range(5):
        start = perf_counter()
        assert run(0, *args, stats, 22)
        times.append((perf_counter() - start) * 1000)
        if reference is None:
            reference = list(stats)
        assert list(stats) == reference
    return reference, median(times)


def verify(args, stats, outcome):
    cadence, horizon, brake, retry, observe = args
    (selected, initial, blocked, x, z, rear, ticks, floor, choice, contact, plans,
     dv, offset, ack, code, casts, detected, stop, origin, travel, resumed, rail) = stats
    assert selected == 1 and initial == 4 and choice == 2 and blocked == 1
    assert ticks == floor and dv < .1001 and code == outcome and 0 <= casts <= 64
    if code == 4:
        assert contact and not detected and not plans and not ack
        return
    assert detected >= 5 and detected % cadence == 0
    assert stop > 0 and origin > 13.95
    if code == 2:
        assert origin-stop < 13.95 and not plans and not ack
        assert contact == observe
        if not observe:
            assert ticks == 100+detected and abs(x-origin)<.001
        return
    assert not contact and abs(stop-travel) < .001
    if code == 3:
        assert not retry and not resumed and not plans and not ack
    else:
        assert retry and resumed >= 25 and ticks == 482+resumed
        assert plans == ack == 1 and abs(x-17) < .005 and abs(z-5) < .005


handler = partial(SimpleHTTPRequestHandler, directory=folder)
with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever, daemon=True).start()
    browser = runner.chromium.launch(executable_path=shutil.which("chromium"))
    page = browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
    page.evaluate("""async () => {
      const {create}=await import("./engine.mjs");
      const engine=await create();
      const {api,key,alloc}=engine, out=alloc(22);
      window.release=engine.close;
      window.cross=args=>{
        const times=[];
        let reference;
        for(let i=0;i<5;i++){
          const start=performance.now();
          if(!api.lockgate_divert(key,...args,out,22))throw Error("divert");
          times.push(performance.now()-start);
          const stats=new Float32Array(api.memory.buffer,out,22);
          reference??=[...stats];
          if(stats.some((v,j)=>v!==reference[j]))throw Error("unstable replay");
        }
        return [reference,times.sort((a,b)=>a-b)[2]];
      };
    }""")
    for args, outcome in [
        ([0,20,5,1,0],4), ([1,20,5,1,0],1), ([5,20,5,1,0],1),
        ([10,20,5,1,0],1), ([14,20,5,1,0],1), ([15,20,5,1,0],2),
        ([15,20,5,1,1],2), ([20,20,5,1,0],4), ([1,2,5,1,0],2),
        ([1,2,5,1,1],2), ([1,4,5,1,0],1), ([1,20,1,1,0],1),
        ([10,20,1,1,0],2), ([10,20,1,1,1],2), ([1,20,5,0,0],3)
    ]:
        ref, ms = native(args)
        web, web_ms = page.evaluate("args=>cross(args)", args)
        for result in (ref, web):
            verify(args, result, outcome)
        assert all(abs(a-b) < .001 for a,b in zip(ref, web, strict=True)), (ref, web)
        print(args, outcome, [round(x, 5) for x in ref], "ms", round(ms, 3), round(web_ms, 3), flush=True)
    page.evaluate("()=>release()")
    browser.close()
    server.shutdown()
