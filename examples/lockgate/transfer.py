"""Paired route timings and a shared-exit stress case on the same two decks."""
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import shutil
from statistics import median
from threading import Thread
from playwright.sync_api import sync_playwright
from seams import scenarios
from chunks import folder, lib, span

profile = lib.lockgate_terrain_profile
profile.argtypes = span*2+[c.c_uint32]*2+span*2
profile.restype = c.c_bool


def native(base, change, mode, shared):
    trace, stats = (c.c_float*1802)(), (c.c_float*12)()
    assert profile(base, len(base), change, len(change), mode, shared,
                   trace, len(trace), stats, len(stats))
    return list(trace), list(stats)


def setup(page, recipes):
    page.evaluate("""async inputs=>{
      const {create}=await import("./engine.mjs");
      const data=inputs.map(a=>Uint8Array.from(a));
      const {api,alloc,pack}=await create();
      const ptr=alloc(1802),stats=alloc(213),pairs=alloc(400);
      const read=(p,n)=>[...new Float32Array(api.memory.buffer,p,n)];
      window.measure=([id,mode,shared,spans])=>{
        const recipes=pack(data[0],data[id]);
        if(spans){
          if(spans.length!==400)throw Error("Expected 200 routes");
          new Float32Array(api.memory.buffer,pairs,400).set(spans);
          if(!api.lockgate_terrain_spans(...recipes,mode,shared,pairs,400,ptr,1802,stats,213))
            throw Error("Span replay failed");
          return [read(ptr,1802),read(stats,213)];
        }
        if(!api.lockgate_terrain_profile(...recipes,mode,shared,ptr,1802,stats,12))
          throw Error("Terrain run failed");
        return [read(ptr,1802),read(stats,12)];
      };
    }""", [list(x) for x in recipes])


def measure(page, recipes, shared, repeats):
    samples = {host: [] for host in ("native", "Chromium")}
    oracles = {}
    for repeat in range(repeats+1):
        for deck in (1, 2):
            paired = {host: {} for host in samples}
            for mode in ((0, 1, 2) if repeat%2 == 0 else (2, 1, 0)):
                ref, a = native(recipes[0], recipes[deck], mode, shared)
                web, b = page.evaluate("args=>window.measure(args)", [deck, mode, shared])
                assert ref[-2:] == [100 if mode == 2 else 0, 150]
                for host, trace, row in (("native", ref, a), ("Chromium", web, b)):
                    assert all(t >= 0 for t in row)
                    reference = oracles.setdefault((host, deck), (trace[:-2], row[6:]))
                    assert (trace[:-2], row[6:]) == reference
                    paired[host][mode] = row
                assert all(abs(x-y)<.0001 for x,y in zip(ref, web, strict=True))
                assert a[6:] == b[6:], (a, b)
                if shared:
                    assert a[6] == 50 and a[11] == a[7]
                    assert a[9] == (98 if shared == 2 else 0)
                    for i in range(100, 150):
                        x, _, z = ref[9*i+6:9*i+9]
                        assert (x-30)**2+(z-4)**2 <= .01001
            if repeat:
                for host in samples:
                    samples[host].append(paired[host])
    for host, pairs in samples.items():
        print(host, "exit policy", shared, "pairs", len(pairs))
        print("mode / update, stale, claims, planning, funnel, physics (us) /",
              "arrivals, last tick, worst travel, release, contact samples, steps /",
              "navigation (us)")
        for mode in range(3):
            rows = [p[mode] for p in pairs]
            print(mode, "medians", *map(median, zip(*rows)), "navigation",
                  median(sum(r[:5]) for r in rows))
        for baseline in (0, 1):
            deltas = [sum(p[2][:5])-sum(p[baseline][:5]) for p in pairs]
            print("selective minus", baseline, "us", median(deltas), "range", min(deltas), max(deltas),
                  "faster", sum(d<0 for d in deltas))
        print("estimated verification us", median(p[2][0]-p[1][0] for p in pairs), flush=True)


def main():
    recipes, _, _ = scenarios()
    handler = partial(SimpleHTTPRequestHandler, directory=folder)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as runner:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = runner.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
        setup(page, recipes)
        try:
            measure(page, recipes, 0, 8)
            measure(page, recipes, 1, 2)
            measure(page, recipes, 2, 2)
        finally:
            browser.close()
            server.shutdown()


if __name__ == "__main__":
    main()
