"""Measure congestion in the physical Lockgate crossing on both solver targets."""
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from time import perf_counter
import ctypes as c
import shutil
from playwright.sync_api import sync_playwright

folder=Path(__file__).resolve().parents[2]/"target/lockgate"
crowd=c.CDLL(str(folder/"run.so")).lockgate_bridge
crowd.argtypes=[c.c_uint32,c.c_uint32,c.c_uint32,c.c_float,c.c_uint32,c.c_void_p,c.c_size_t]
crowd.restype=c.c_bool
output=(c.c_float*20)()
cases=[(16,8,.45,32),(50,8,.45,32),(50,8,.45,20),(200,8,.45,32),(200,8,.45,4)]
fields=("arrived steps first last separation gate pairs wall queries steers clipped stalled "
        "departures acknowledgements support crossing active tested exhaustive min_y").split()
native={}

def report(host,case,ms,values):
    count,_,_,interval=case
    m=dict(zip(fields,values,strict=True))
    print(host,case,round(ms,2),"ms",m,flush=True)
    assert m["arrived"]==m["acknowledgements"]==m["departures"]==count
    assert 145<m["first"]<=m["last"]==m["steps"]<400+10*count
    assert m["support"]>=10*count and m["min_y"]>.14
    assert .26<m["separation"]<.31 and 1<m["crossing"]<=m["active"]<=count
    if interval==4:
        assert m["active"]==count
    assert m["gate"]>0 and m["pairs"]>0 and m["stalled"]>0
    assert 0<m["tested"]<m["exhaustive"]*.5 and m["steers"]>0
    return m

assert not crowd(0,16,8,.45,0,output,20)
assert not crowd(0,16,8,.45,32,output,19)
for case in cases:
    start=perf_counter()
    assert crowd(0,*case,output,20)
    native[case]=report("native",case,1000*(perf_counter()-start),list(output))

with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=folder)) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
    page=browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
    for case in cases:
        result=page.evaluate("""async ([n,substeps,blend,interval])=>{
            const {create}=await import('./engine.mjs');
            const {api,key,alloc,close}=await create();
            try{
                const ptr=alloc(20);
                const t=performance.now();
                if(!api.lockgate_bridge(key,n,substeps,blend,interval,ptr,20))throw Error('Crowd failed');
                return [performance.now()-t,...new Float32Array(api.memory.buffer,ptr,20)];
            }finally{close()}
        }""",list(case))
        m=report("browser",case,result[0],result[1:])
        ref=native[case]
        assert abs(m["separation"]-ref["separation"])<.015
        assert abs(m["last"]-ref["last"])<ref["last"]*.1
        for name in ["pairs","gate","support","queries"]:
            assert abs(m[name]-ref[name])<=ref[name]*.15
    browser.close()
    server.shutdown()
