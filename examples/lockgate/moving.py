"""Compare native and WASM moving-target predictions and measured contacts."""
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
run = c.CDLL(str(folder / "run.so")).lockgate_moving
run.argtypes = [c.c_uint32, c.c_float, c.c_float, c.c_uint32, c.c_uint32, c.c_void_p, c.c_size_t]
run.restype = c.c_bool


def native(args):
    stats = (c.c_float * 12)()
    times = []
    reference = None
    for _ in range(7):
        start = perf_counter()
        assert run(0, *args, stats, 12)
        times.append((perf_counter() - start) * 1000)
        if reference is None:
            reference = list(stats)
        assert list(stats) == reference
    return reference, median(times)


def verify(case, speed, stats):
    link, casts, first, lead, held, ticks, hits, ack, floor, gap, x, unsafe = stats
    assert link == 71 and 1 <= casts <= 361 and floor == ticks <= 180
    if case == "preflight":
        assert casts == 1 and hits > 0 and not ack
    elif case == "short":
        assert unsafe and not ack and not hits and 0 < lead <= .06
    elif case == "frozen" or (case == "sparse" and speed > 4):
        assert unsafe and hits > 0 and not ack
    else:
        assert 1 < first < 50 and .3 < lead <= .4 and held > 0
        assert ack and not hits and not unsafe and gap > 0 and abs(x - 17) < .005
        assert ticks == 100 + held


handler = partial(SimpleHTTPRequestHandler, directory=folder)
with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever, daemon=True).start()
    browser = runner.chromium.launch(executable_path=shutil.which("chromium"))
    page = browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
    page.evaluate("""async () => {
      const {create}=await import("./engine.mjs");
      const engine=await create();
      const {api,key,alloc}=engine, out=alloc(12);
      window.release=engine.close;
      window.cross=args=>{
        const times=[];
        let reference;
        for(let i=0;i<7;i++){
          const start=performance.now();
          if(!api.lockgate_moving(key,...args,out,12))throw Error("moving");
          times.push(performance.now()-start);
          const stats=new Float32Array(api.memory.buffer,out,12);
          reference??=[...stats];
          if(stats.some((v,j)=>v!==reference[j]))throw Error("unstable replay");
        }
        return [reference,times.sort((a,b)=>a-b)[3]];
      };
    }""")
    for speed in [4, 8, 16]:
        for case, forecast, horizon, interval in [
                ("preflight", 0, 20, 0), ("frozen", 0, 20, 1),
                ("short", speed, 3, 1), ("sparse", speed, 20, 25),
                ("periodic", speed, 20, 5), ("every", speed, 20, 1)]:
            args = [speed, forecast, horizon, interval]
            ref, ms = native(args)
            web, web_ms = page.evaluate("args=>cross(args)", args)
            for result in (ref, web):
                verify(case, speed, result)
            assert all(abs(a-b) < .001 for a,b in zip(ref, web, strict=True)), (ref, web)
            print(case, speed, [round(x, 5) for x in ref], "ms", round(ms, 3), round(web_ms, 3), flush=True)
    page.evaluate("()=>release()")
    browser.close()
    server.shutdown()
