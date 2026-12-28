"""Measure congestion in the Lockgate approach on both solver targets."""
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from time import perf_counter
import ctypes as c
import shutil
from playwright.sync_api import sync_playwright

folder=Path(__file__).resolve().parents[2]/"target/lockgate"
crowd=c.CDLL(str(folder/"run.so")).lockgate_crowd
crowd.argtypes=[c.c_uint32,c.c_uint32,c.c_uint32,c.c_float,c.c_void_p,c.c_size_t]
crowd.restype=c.c_bool
output=(c.c_float*12)()
cases=[(16,8,.45),(50,8,0),(50,8,.45),(200,2,.45),(200,8,.45)]
fields="arrived steps first last separation gate pairs wall queries steers clipped stalled".split()
native={}

def report(host,case,ms,values):
    count,substeps,blend=case
    m=dict(zip(fields,values,strict=True))
    print(host,case,round(ms,2),"ms",round(ms/m["steps"],3),"ms/step",m,flush=True)
    assert m["arrived"]==count and 145<m["first"]<=m["last"]==m["steps"]<400
    assert m["gate"]>0 and m["pairs"]>0 and m["wall"]>0
    assert m["queries"]>=count*145 and m["stalled"]>0
    assert (m["steers"]>0)==(blend>0)
    assert (0.26 if substeps==8 else 0.22)<m["separation"]<0.31
    return m

for case in cases:
    start=perf_counter()
    assert crowd(0,*case,output,12)
    native[case]=report("native",case,1000*(perf_counter()-start),list(output))
assert not crowd(0,201,8,.45,output,12)
assert not crowd(0,16,0,.45,output,12)
assert not crowd(0,16,8,float("nan"),output,12)

with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=folder)) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
    page=browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
    for case in cases:
        result=page.evaluate("""async ([n,substeps,blend])=>{
            const {create}=await import('./engine.mjs');
            const {api,key,alloc,close}=await create();
            try{
                const ptr=alloc(12);
                const t=performance.now();
                if(!api.lockgate_crowd(key,n,substeps,blend,ptr,12))throw Error('Crowd failed');
                return [performance.now()-t,...new Float32Array(api.memory.buffer,ptr,12)];
            }finally{close()}
        }""",list(case))
        m=report("browser",case,result[0],result[1:])
        ref=native[case]
        # Compare aggregate congestion and clearance, not agent order.
        assert abs(m["first"]-ref["first"])<=5
        assert abs(m["last"]-ref["last"])<=15
        assert abs(m["separation"]-ref["separation"])<.025
        for name in ["gate","pairs","queries"]:
            assert abs(m[name]-ref[name])<=ref[name]*.15
    browser.close()
    server.shutdown()
