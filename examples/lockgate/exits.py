"""Measure blocked exits, bounded retries and reopening on the four-way junction."""
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from time import perf_counter
import ctypes as c
import shutil
from playwright.sync_api import sync_playwright

folder=Path(__file__).resolve().parents[2]/"target/lockgate"
crowd=c.CDLL(str(folder/"run.so")).lockgate_exits
crowd.argtypes=[c.c_uint32,c.c_uint32,c.c_uint32,c.c_void_p,c.c_size_t]
crowd.restype=c.c_bool
output=(c.c_float*31)()
cases=[(n,limit) for n in (50,200) for limit in (2,4,8)]
fields=("arrived first last longest separation pairs transverse opposite wall "
        "queries steers clipped peak wait active crossing detours plans "
        "gate rejected redirected resumed alternate east worst total first_east last_east "
        "update_peak pending updates").split()
native={}

def report(host,case,ms,values):
    count,limit=case
    m=dict(zip(fields,values,strict=True))
    print(host,case,round(ms,2),"ms",m,flush=True)
    affected=(count+3)//4
    assert m["plans"]==m["arrived"]==count and m["pending"]==0
    assert m["peak"]==m["update_peak"]==limit
    assert m["rejected"]==m["redirected"]==affected
    assert m["updates"]==2*affected+m["resumed"]
    assert m["alternate"]+m["east"]==affected and m["east"]==m["resumed"]>0
    assert m["alternate"]>0 and m["east"]>=count//8
    assert m["gate"]>0 and 265<=m["first_east"]<=m["last_east"]<=m["last"]<1000
    assert m["pairs"]>=m["transverse"]+m["opposite"]>0 and m["steers"]>0
    assert .26<m["separation"]<.31
    # Each unsuccessful request joins the tail once. Only unfinished
    # requests need a fresh destination when the barrier opens.
    delay=[i//limit for i in range(affected,2*affected)]
    delay.extend(i//limit for i in range(int(m["resumed"])))
    assert m["worst"]==max(delay) and m["total"]==sum(delay)
    print("mean update wait ms",round(40*m["total"]/len(delay),2),
          "worst ms",40*m["worst"],"first east arrival after reopening ms",
          40*(m["first_east"]-265),flush=True)
    return m

for case in cases:
    start=perf_counter()
    assert crowd(0,*case,output,31),case
    native[case]=report("native",case,1000*(perf_counter()-start),list(output))
assert not crowd(0,201,8,output,31)
assert not crowd(0,50,1,output,31)
assert not crowd(0,50,4,output,30)

with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=folder)) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
    page=browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
    for case in cases:
        result=page.evaluate("""async ([n,limit])=>{
            const {create}=await import('./engine.mjs');
            const {api,key,alloc,close}=await create();
            try{
                const ptr=alloc(31);
                const t=performance.now();
                if(!api.lockgate_exits(key,n,limit,ptr,31))throw Error('Crowd failed');
                return [performance.now()-t,...new Float32Array(api.memory.buffer,ptr,31)];
            }finally{close()}
        }""",list(case))
        m=report("browser",case,result[0],result[1:])
        ref=native[case]
        for name in ("peak","wait","plans","arrived","rejected","worst"):
            assert m[name]==ref[name]
        assert abs(m["separation"]-ref["separation"])<.025
        assert abs(m["last"]-ref["last"])<.35*ref["last"]
    browser.close()
    server.shutdown()
