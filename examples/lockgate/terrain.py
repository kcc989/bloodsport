"""Compare all body poses and funnel endpoints after selective and full bakes."""
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import shutil
from statistics import median
from threading import Thread
from time import perf_counter
from playwright.sync_api import sync_playwright
from seams import scenarios
from chunks import folder, lib, span

run = lib.lockgate_terrain
run.argtypes = span*2+[c.c_bool]+span
run.restype = c.c_bool


def native(base, edit, selective):
    trace = (c.c_float*1802)()
    start = perf_counter()
    assert run(base, len(base), edit, len(edit), selective, trace, len(trace))
    return list(trace), (perf_counter()-start)*1000


def browser_run(page, base, edit, selective):
    return page.evaluate("""async ([original,change,selective])=>{
      const {create}=await import("./engine.mjs");
      const {api,alloc,pack}=await create();
      const ptr=alloc(1802), recipes=pack(original,change);
      const start=performance.now();
      if(!api.lockgate_terrain(...recipes,selective,ptr,1802))throw Error("Terrain run failed");
      return [[...new Float32Array(api.memory.buffer,ptr,1802)],performance.now()-start];
    }""", [list(base), list(edit), selective])


def main():
    recipes, _, _ = scenarios()
    handler = partial(SimpleHTTPRequestHandler, directory=folder)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as runner:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = runner.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
        samples = {False: [], True: []}
        oracles = {}
        for repeat in range(5):
            for idx in (1, 2):
                for keep in ((True, False) if repeat%2 else (False, True)):
                    ref, ms = native(recipes[0], recipes[idx], keep)
                    actual, web_ms = browser_run(page, recipes[0], recipes[idx], keep)
                    assert ref[-2:] == [100 if keep else 0, 150]
                    assert all(abs(a-b)<.0001 for a,b in zip(ref, actual, strict=True))
                    if not keep:
                        oracles.setdefault(idx, ref[:-2])
                    assert oracles[idx] == ref[:-2]
                    for i in range(200):
                        line = ref[9*i:9*i+9]
                        if i//50 == idx-1:
                            assert line[:6] == [0]*6 and line[6] == 2
                        else:
                            assert line[3] == (14 if i<100 else 30)
                            assert all(abs(a-b)<.001 for a,b in zip(line[3:6],line[6:]))
                    if repeat:
                        samples[keep].append((ms, web_ms))
        for keep, values in samples.items():
            print("selective", keep, "median native/browser ms", *map(median, zip(*values)))
        browser.close()
        server.shutdown()


if __name__ == "__main__":
    main()
