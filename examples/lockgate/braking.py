"""Compare native and WASM bounded braking, retreat and restart."""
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
run = c.CDLL(str(folder / "run.so")).lockgate_braking
run.argtypes = [c.c_uint32, c.c_float, c.c_float, c.c_uint32, c.c_uint32, c.c_uint32, c.c_void_p, c.c_size_t]
run.restype = c.c_bool


def native(args):
    stats = (c.c_float * 17)()
    times = []
    reference = None
    for _ in range(5):
        start = perf_counter()
        assert run(0, *args, stats, 17)
        times.append((perf_counter() - start) * 1000)
        if reference is None:
            reference = list(stats)
        assert list(stats) == reference
    return reference, median(times)


def verify(args, result, outcome):
    cap, accel, horizon, interval, cancel = args
    (brake, expected, measured, returned, plans, ack, hit, ticks, dv,
     floor, casts, x, stopped, updates, restart, retired, pose) = result
    assert ticks == floor < 400 and 0 < casts <= 400 and dv <= accel*.02 + 1e-5
    assert updates >= 2
    if outcome == "direct":
        assert ack and not (brake or hit or plans or retired)
        return
    assert retired and brake and (brake-1) % interval == 0
    # Independent sum of post-command travel, starting at cruise.
    assert abs(expected - sum(max(0, cap-i*accel*.02)*.02 for i in range(1,151))) < .001
    if outcome == "hit":
        assert hit and not (plans or ack or restart)
        return
    assert not hit and abs(expected-measured) < .001 and 13 < stopped < 14.6
    if cancel:
        assert x == stopped and not (returned or plans or ack or restart)
    else:
        assert restart >= returned > brake and abs(pose-13) < .002
        assert plans == ack == 1 and abs(x-17) < .002 and updates == 4


def throughput(page, pose):
    batch = c.CDLL(str(folder / "run.so")).lockgate_replans
    batch.argtypes = [c.c_uint32, c.c_float, c.c_uint32]
    batch.restype = c.c_bool
    assert not batch(0, pose, 513) and not batch(0, 14, 1)
    times = []
    for _ in range(7):
        start = perf_counter()
        assert batch(0, pose, 512)
        times.append(perf_counter()-start)
    web = page.evaluate("pose=>burst(pose)", pose)
    print("replans/s native/web", round(512/median(times)), round(512000/web))


handler = partial(SimpleHTTPRequestHandler, directory=folder)
with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever, daemon=True).start()
    browser = runner.chromium.launch(executable_path=shutil.which("chromium"))
    page = browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
    page.evaluate("""async () => {
      const {create}=await import("./engine.mjs");
      const engine=await create();
      const {api,key,alloc}=engine, out=alloc(17);
      window.release=engine.close;
      window.burst=pose=>{
        const times=[];
        if(api.lockgate_replans(key,pose,513)||api.lockgate_replans(key,14,1))throw Error("bounds");
        for(let i=0;i<7;i++){
          const start=performance.now();
          if(!api.lockgate_replans(key,pose,512))throw Error("replan");
          times.push(performance.now()-start);
        }
        return times.sort((a,b)=>a-b)[3];
      };
      window.cross=args=>{
        const times=[];
        let reference;
        for(let i=0;i<5;i++){
          const start=performance.now();
          if(!api.lockgate_braking(key,...args,out,17))throw Error("braking");
          times.push(performance.now()-start);
          const stats=new Float32Array(api.memory.buffer,out,17);
          reference??=[...stats];
          if(stats.some((v,j)=>v!==reference[j]))throw Error("unstable replay");
        }
        return [reference,times.sort((a,b)=>a-b)[2]];
      };
    }""")
    for args, outcome in [
        ([2,5,30,1,0], "recover"), ([2,5,30,5,0], "recover"),
        ([2,5,30,15,0], "recover"), ([2,5,30,35,0], "hit"),
        ([2,5,10,1,0], "hit"), ([2,2,30,1,0], "hit"),
        ([2,4,30,1,0], "recover"), ([2,8,30,1,0], "recover"),
        ([2,5,30,1,1], "cancel"), ([2.5,5,30,1,0], "direct"),
        ([1.5,5,30,1,0], "recover")
    ]:
        ref, ms = native(args)
        web, web_ms = page.evaluate("args=>cross(args)", args)
        for result in (ref, web):
            verify(args, result, outcome)
        assert all(abs(a-b) < .001 for a,b in zip(ref, web, strict=True)), (ref, web)
        print(args, outcome, [round(x, 5) for x in ref], "ms", round(ms, 3), round(web_ms, 3), flush=True)
    throughput(page, ref[16])
    page.evaluate("()=>release()")
    browser.close()
    server.shutdown()
