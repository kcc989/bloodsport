"""Verify admission closure, drain, topology replacement and fair resumption."""
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from time import perf_counter
import ctypes as c
import shutil
from playwright.sync_api import sync_playwright

folder=Path(__file__).resolve().parents[2]/"target/lockgate"
crowd=c.CDLL(str(folder/"run.so")).lockgate_dispatch
crowd.argtypes=[c.c_uint32,c.c_uint32,c.c_uint32,c.c_uint32,c.c_uint32,c.c_void_p,c.c_size_t]
crowd.restype=c.c_bool
output=(c.c_float*33)()
cases=[(50,0,0),(50,25,0),(50,25,1),(200,25,0),(200,25,1)]
fields=("arrived steps first last separation gate pairs wall queries steers clipped stalled "
        "departures acknowledgements support crossing active tested exhaustive min_y "
        "requested draining drained_at revoked replanned resumed max_wait total_wait "
        "priority regular link expired overrides").split()
native={}
baselines={}

def report(host,case,ms,values):
    count,bonus,mode=case
    m=dict(zip(fields,values,strict=True))
    print(host,case,round(ms,2),"ms",m,flush=True)
    assert m["requested"]==m["arrived"]==m["departures"]==m["acknowledgements"]==count
    assert m["regular"]+m["priority"]==count and m["priority"]==count/5
    assert m["draining"]>0 and 200<m["drained_at"]<340<m["resumed"]
    assert m["link"]==72 and 0<m["replanned"]<count
    assert m["revoked"]==1 and m["expired"]>0
    assert m["replanned"]+m["draining"]==count
    assert m["max_wait"]<m["last"] and m["last"]==m["steps"]
    assert m["support"]>=10*count and m["active"]==count
    assert .25<m["separation"]<.31 and m["min_y"]>.14
    if bonus==0:
        assert m["overrides"]==0
    else:
        assert m["overrides"]>0
    if mode==0:
        baselines[host,count,bonus]=m
    else:
        ref=baselines[host,count,bonus]
        for key in ("gate","draining","drained_at","revoked","replanned","first"):
            assert m[key]==ref[key]
        assert m["max_wait"]<ref["max_wait"] and m["total_wait"]<ref["total_wait"]
        assert m["pairs"]<ref["pairs"]
        assert m["separation"]>.275 and m["separation"]>=ref["separation"]-.005
    return m

assert not crowd(0,0,50,25,0,output,33)
assert not crowd(0,1,50,101,0,output,33)
assert not crowd(0,1,50,25,2,output,33)
for case in cases:
    start=perf_counter()
    assert crowd(0,1,*case,output,33)
    native[case]=report("native",case,1000*(perf_counter()-start),list(output))

with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=folder)) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
    page=browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
    for case in cases:
        result=page.evaluate("""async ([n,bonus,mode])=>{
            const {create}=await import('./engine.mjs');
            const {api,key,alloc,close,replacement}=await create();
            try{
                const ptr=alloc(33);
                const next=await replacement();
                const t=performance.now();
                if(!api.lockgate_dispatch(key,next,n,bonus,mode,ptr,33))throw Error('Crowd failed');
                return [performance.now()-t,...new Float32Array(api.memory.buffer,ptr,33)];
            }finally{close()}
        }""",list(case))
        m=report("browser",case,result[0],result[1:])
        ref=native[case]
        assert abs(m["separation"]-ref["separation"])<.025
        assert abs(m["last"]-ref["last"])<ref["last"]*.25
    browser.close()
    server.shutdown()
