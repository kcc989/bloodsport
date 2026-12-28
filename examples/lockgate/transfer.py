"""Paired route timings and a shared-exit stress case on the same two decks."""
import argparse
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
from statistics import median
from threading import Thread
from playwright.sync_api import sync_playwright
from seams import scenarios
from chunks import folder, lib, span

profile = lib.lockgate_terrain_profile
profile.argtypes = [c.c_uint32]+span*2+[c.c_uint32]*2+span*2
profile.restype = c.c_bool


def native(base, change, mode, shared):
    trace, stats = (c.c_float*1802)(), (c.c_float*12)()
    assert profile(0, base, len(base), change, len(change), mode, shared,
                   trace, len(trace), stats, len(stats))
    return list(trace), list(stats)


def setup(page, recipes):
    page.evaluate("""async inputs=>{
      const {create}=await import("./engine.mjs");
      const {recipeCache}=await import("./recipe.mjs");
      const data=inputs.map(a=>Uint8Array.from(a));
      let cache,change,current,publication;
      // Time host publication separately from Recast rasterization. Both
      // calls include adoption and retirement. Only one checks candidates.
      let instrumented;
      const source={heights(host,...args){
        if(!instrumented){
          instrumented=Object.create(host);
          for(const fn of ["replace","replaceSelective"]){
            instrumented[fn]=(...params)=>{
              const start=performance.now();
              const fresh=host[fn](...params);
              publication=(performance.now()-start)*1000;
              return fresh;
            };
          }
        }
        return cache.heights(instrumented,...args);
      }};
      const origin=performance.now();
      const engine=await create({
        lockgate_elapsed:()=>Math.floor((performance.now()-origin)*1000),
        lockgate_patch:(key,mode,budget,keep)=>{
          if(key!==current || keep!==Number(mode===2))throw Error("Unexpected mode");
          if(mode){
            current=engine.updateHeights(source,key,change,budget,Boolean(keep));
            if(!current || cache.stats().rasterized!==6)throw Error("Height update failed");
          }else{
            current=engine.adoptRecipe(change);
            if(!engine.api.lockgate_chunk_close(key))throw Error("Retirement failed");
          }
          return current;
        }
      });
      const ptr=engine.alloc(1802),stats=engine.alloc(213),pairs=engine.alloc(400);
      const read=(p,n)=>[...new Float32Array(engine.api.memory.buffer,p,n)];
      window.measure=([id,mode,shared,spans])=>{
        publication=0;
        cache=recipeCache();
        change=data[id];
        current=engine.updateHeights(source,0,data[0],64);
        try{
          if(spans){
            if(spans.length!==400)throw Error("Expected 200 routes");
            new Float32Array(engine.api.memory.buffer,pairs,400).set(spans);
            if(!engine.api.lockgate_terrain_spans(current,0,0,0,0,mode,shared,pairs,400,ptr,1802,stats,213))
              throw Error("Span replay failed");
            return [read(ptr,1802),read(stats,213),publication];
          }
          if(!engine.api.lockgate_terrain_profile(current,0,0,0,0,mode,shared,ptr,1802,stats,12))
            throw Error("Terrain run failed");
          return [read(ptr,1802),read(stats,12),publication];
        }finally{engine.api.lockgate_chunk_close(current);cache.clear()}
      };
      window.finish=()=>engine.close();
    }""", [list(x) for x in recipes])


def measure(page, recipes, shared, repeats):
    samples = {host: [] for host in ("native", "Chromium")}
    oracles = {}
    for repeat in range(repeats+1):
        for deck in (1, 2):
            paired = {host: {} for host in samples}
            for mode in ((0, 1, 2) if repeat%2 == 0 else (2, 1, 0)):
                ref, a = native(recipes[0], recipes[deck], mode, shared)
                web, b, publication = page.evaluate("args=>window.measure(args)", [deck, mode, shared])
                assert ref[-2:] == [100 if mode == 2 else 0, 150]
                for host, trace, row in (("native", ref, a), ("Chromium", web, b)):
                    assert all(t >= 0 for t in row)
                    reference = oracles.setdefault((host, deck), (trace[:-2], row[6:]))
                    assert (trace[:-2], row[6:]) == reference
                    paired[host][mode] = row + ([publication] if host == "Chromium" else [])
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
              "browser publication (us) / navigation (us)")
        for mode in range(3):
            rows = [p[mode] for p in pairs]
            print(mode, "medians", *map(median, zip(*rows)), "navigation",
                  median(sum(r[:5]) for r in rows))
        for baseline in (0, 1):
            deltas = [sum(p[2][:5])-sum(p[baseline][:5]) for p in pairs]
            print("selective minus", baseline, "us", median(deltas), "range", min(deltas), max(deltas),
                  "faster", sum(d<0 for d in deltas))
        index = 12 if host == "Chromium" else 0
        print("estimated verification us", median(p[2][index]-p[1][index] for p in pairs), flush=True)


def compare_host(browser, current, url, recipes, previous):
    """Optional paired browser comparison with a local trusted host module."""
    baseline = browser.new_page()
    baseline.route("**/host.mjs", lambda route: route.fulfill(path=previous, content_type="text/javascript"))
    baseline.goto(url)
    setup(baseline, recipes)
    pages = [baseline, current]
    samples = []
    try:
        for repeat in range(14):
            for deck in (1, 2):
                results = [None, None]
                for i in ((0, 1) if repeat%2 == 0 else (1, 0)):
                    results[i] = pages[i].evaluate("args=>window.measure(args)", [deck, 2, 0])
                assert results[0][0] == results[1][0]
                if repeat >= 2:
                    samples.append([r[2] for r in results])
        print("Chromium publication us previous/current", *map(median, zip(*samples)),
              "paired delta", median(b-a for a,b in samples),
              "faster", sum(b<a for a,b in samples), "of", len(samples))
    finally:
        baseline.evaluate("()=>window.finish()")
        baseline.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--previous-host", type=Path, help="Trusted local host.mjs for a publication comparison")
    args = parser.parse_args()
    recipes, _, _ = scenarios()
    handler = partial(SimpleHTTPRequestHandler, directory=folder)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as runner:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = runner.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        url = f"http://127.0.0.1:{server.server_port}/live.html"
        page.goto(url)
        setup(page, recipes)
        try:
            if args.previous_host:
                compare_host(browser, page, url, recipes, args.previous_host.resolve())
            measure(page, recipes, 0, 8)
            measure(page, recipes, 1, 2)
            measure(page, recipes, 2, 2)
        finally:
            page.evaluate("()=>window.finish()")
            browser.close()
            server.shutdown()


if __name__ == "__main__":
    main()
