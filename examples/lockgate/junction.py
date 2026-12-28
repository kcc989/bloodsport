"""Compare four-way Rapier junction flows on both solver targets."""
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from time import perf_counter
import ctypes as c
import shutil
from playwright.sync_api import sync_playwright

folder=Path(__file__).resolve().parents[2]/"target/lockgate"
crowd=c.CDLL(str(folder/"run.so")).lockgate_junction
crowd.argtypes=[c.c_uint32,c.c_uint32,c.c_uint32,c.c_uint32,c.c_float,c.c_void_p,c.c_size_t]
crowd.restype=c.c_bool
output=(c.c_float*18)()
cases=[(50,8,4,.45),(200,8,8,0),(200,8,8,.45),(200,8,4,.45),(200,12,2,.45),
       (200,6,8,.45),(200,6,1,.45)]
fields=("arrived first last longest separation pairs transverse opposite wall "
        "queries steers clipped peak wait active crossing detours plans").split()
native={}

def report(host,case,ms,values):
    count,interval,limit,blend=case
    m=dict(zip(fields,values,strict=True))
    print(host,case,round(ms,2),"ms",m,flush=True)
    assert m["arrived"]==m["plans"]==count and 60<m["first"]<m["last"]<1000
    assert m["peak"]==limit and m["queries"]>=count*60 and m["detours"]>0
    assert 10<m["crossing"]<=m["active"]<=count
    assert 0<m["opposite"] and 0<m["transverse"] and 0<m["clipped"]
    assert m["pairs"]>=m["opposite"]+m["transverse"] and m["wall"]>0
    assert .26<m["separation"]<.31
    assert (m["steers"]>0)==(blend>0)
    # Independent FIFO service schedule for an eight-request arrival wave.
    arrivals=[i//8*interval for i in range(count)]
    served=[]
    for i,tick in enumerate(arrivals):
        served.append(max(tick,served[i-limit]+1) if i>=limit else tick)
    assert m["wait"]==max(stop-start for start,stop in zip(arrivals,served))
    assert m["wait"]<m["longest"]<=m["last"]
    return m

for case in cases:
    start=perf_counter()
    assert crowd(0,*case,output,18),case
    native[case]=report("native",case,1000*(perf_counter()-start),list(output))
assert not crowd(0,201,8,4,.45,output,18)
assert not crowd(0,16,0,4,.45,output,18)
assert not crowd(0,16,8,0,.45,output,18)
assert not crowd(0,16,8,4,float("nan"),output,18)

with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=folder)) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
    page=browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
    for case in cases:
        result=page.evaluate("""async ([n,interval,limit,blend])=>{
            const {create}=await import('./engine.mjs');
            const {api,key,alloc,close}=await create();
            try{
                const ptr=alloc(18);
                const t=performance.now();
                if(!api.lockgate_junction(key,n,interval,limit,blend,ptr,18))throw Error('Crowd failed');
                return [performance.now()-t,...new Float32Array(api.memory.buffer,ptr,18)];
            }finally{close()}
        }""",list(case))
        m=report("browser",case,result[0],result[1:])
        ref=native[case]
        for name in ("peak","wait","plans","arrived"):
            assert m[name]==ref[name]
        assert abs(m["separation"]-ref["separation"])<.025
        assert abs(m["last"]-ref["last"])<.35*ref["last"]
    browser.close()
    server.shutdown()
