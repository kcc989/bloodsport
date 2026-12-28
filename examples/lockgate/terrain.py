"""Compare all body poses and funnel endpoints after selective and full bakes."""
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import shutil
from statistics import median
from struct import pack, pack_into
from threading import Thread
from time import perf_counter
from playwright.sync_api import sync_playwright
from seams import scenarios
from chunks import folder, lib, span

run = lib.lockgate_terrain
run.argtypes = [c.c_uint32]+span*2+[c.c_bool]+span
run.restype = c.c_bool


def native(base, edit, selective):
    trace = (c.c_float*1802)()
    start = perf_counter()
    assert run(0, base, len(base), edit, len(edit), selective, trace, len(trace))
    return list(trace), (perf_counter()-start)*1000


def browser_run(page, base, edit, selective):
    return page.evaluate("""async ([original,change,selective])=>{
      const {create}=await import("./engine.mjs");
      const {recipeCache}=await import("./recipe.mjs");
      const cache=recipeCache(),base=Uint8Array.from(original),data=Uint8Array.from(change);
      const engine=await create({lockgate_patch:(key,_,budget,keep)=>{
        if(keep!==Number(selective))throw Error("Unexpected mode");
        if(keep){
          const next=engine.updateHeights(cache,key,data,budget,true);
          if(!next || cache.stats().rasterized!==6)throw Error("Height update failed");
          return next;
        }
        const next=engine.adoptRecipe(data);
        if(!engine.api.lockgate_chunk_close(key))throw Error("Retirement failed");
        return next;
      }});
      try{
        const ptr=engine.alloc(1802);
        const start=performance.now();
        const key=engine.updateHeights(cache,0,base,16);
        if(!engine.api.lockgate_terrain(key,0,0,0,0,selective,ptr,1802))throw Error("Terrain run failed");
        return [[...new Float32Array(engine.api.memory.buffer,ptr,1802)],performance.now()-start];
      }finally{cache.clear();engine.close()}
    }""", [list(base), list(edit), selective])


def test_expiry(page, base):
    linked = bytearray(base)
    pack_into("<I", linked, 12, 1)
    linked[1200:1200] = pack("<7f3I", 6, .125, 4, 10, .125, 4, .5, 2, 0, 4)
    page.evaluate("""async ([original,link])=>{
      const {create}=await import("./engine.mjs");
      const {recipeCache}=await import("./recipe.mjs");
      const cache=recipeCache(),base=Uint8Array.from(original);
      const engine=await create();
      try{
        const {api,alloc,updateHeights}=engine;
        const ptr=alloc(6);
        new Float32Array(api.memory.buffer,ptr,6).set([18,.125,3,30,.125,3]);
        const key=updateHeights(cache,0,base,16);
        const plan=()=>api.bs_web_nav_plan_query(key,65535,0,.5,ptr,6,0,0);
        const id=plan(), skipped=plan();
        if(id<=0 || skipped<=0)throw Error("Plan failed");
        try{
          updateHeights(cache,key,Uint8Array.from(link),16,true);
          throw Error("Link accepted");
        }catch(e){if(!(e instanceof RangeError))throw e}
        const next=updateHeights(cache,key,base,0,true);
        const claim=api.bs_web_nav_carry_query;
        const fresh=claim(next,key,id);
        if(fresh<=0 || claim(next,key,id)!==0)throw Error("Duplicate claim");
        const last=updateHeights(cache,next,base,0,true);
        if(claim(last,key,skipped)!==-4 || claim(last,key,id)!==-4 || claim(last,next,fresh)<=0)
          throw Error("Generation check failed");
      }finally{cache.clear();engine.close()}
    }""", [list(base), list(linked)])


def main():
    recipes, _, _ = scenarios()
    handler = partial(SimpleHTTPRequestHandler, directory=folder)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as runner:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = runner.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
        test_expiry(page, recipes[0])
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
