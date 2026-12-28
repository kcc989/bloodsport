"""Compare a Rapier barrier alone with a synchronized incremental mesh update."""
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from time import perf_counter
import ctypes as c
import shutil
from playwright.sync_api import sync_playwright

folder=Path(__file__).resolve().parents[2]/"target/lockgate"
crowd=c.CDLL(str(folder/"run.so")).lockgate_works
crowd.argtypes=[c.c_uint32]*4+[c.c_void_p,c.c_size_t]
crowd.restype=c.c_bool
output=(c.c_float*42)()
cases=[(n,limit,mode) for n in (50,200) for limit,mode in [(4,1),(4,2),(4,3),(8,1),(8,2),(8,3)]]
fields=("arrived first last longest separation pairs transverse opposite wall "
        "queries steers clipped peak wait active crossing detours plans "
        "before control close_us close_tiles blocked other open_us open_tiles after "
        "again stale restored worst paused horizontal vertical barrier events changed same "
        "horizontal_wait vertical_wait").split()
native={}

def report(host,case,ms,values):
    count,limit,mode=case
    m=dict(zip(fields+["kept_close","kept_open"],values+([0,0] if mode!=3 else []),strict=True))
    print(host,case,round(ms,2),"ms",m,flush=True)
    assert m["plans"]==m["arrived"]==count and m["events"]==2 and m["peak"]==limit
    assert m["before"]==m["control"]==m["other"]==m["after"]==m["again"]==2
    assert .26<m["separation"]<.31 and m["pairs"]>0 and m["steers"]>0
    if mode==1:
        assert m["barrier"]>0 and m["blocked"]==2
        assert m["close_tiles"]==m["open_tiles"]==m["stale"]==m["restored"]==0
    else:
        assert m["blocked"]==6 and m["close_tiles"]==m["open_tiles"]==1
        kept=m["kept_close"]+m["kept_open"]
        assert m["stale"]==m["restored"]+kept
        assert m["restored"]==m["horizontal"]+m["vertical"]
        if mode==3:
            assert m["kept_close"]==20 and 0<kept<m["stale"]
        assert m["changed"]>0 and m["same"]>0 and m["changed"]+m["same"]==m["restored"]
        # Five waves have arrived at the first change. At the second,
        # recover the surviving population from the total stale handles.
        second=int(m["stale"])-40
        assert 0<second<=count
        waits=[i//limit for size in [int(40-m["kept_close"]),int(second-m["kept_open"])] for i in range(size)]
        assert max(waits)==m["worst"]
        assert sum(waits)==m["paused"]==m["horizontal_wait"]+m["vertical_wait"]
    return m

for case in cases:
    start=perf_counter()
    size=42 if case[2]==3 else 40
    assert crowd(0,*case,output,size),case
    native[case]=report("native",case,1000*(perf_counter()-start),list(output[:size]))
assert not crowd(0,200,3,2,output,40)
assert not crowd(0,200,4,3,output,40)
assert not crowd(0,200,4,4,output,42)
assert not crowd(0,200,4,2,output,39)

with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=folder)) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
    page=browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
    for case in cases:
        result=page.evaluate("""async ([n,limit,mode])=>{
            const {create}=await import('./engine.mjs');
            const {api,key,alloc,close}=await create({},true);
            try{
                const size=mode===3?42:40, ptr=alloc(size);
                const t=performance.now();
                if(!api.lockgate_works(key,n,limit,mode,ptr,size))throw Error('Crowd failed');
                return [performance.now()-t,...new Float32Array(api.memory.buffer,ptr,size)];
            }finally{close()}
        }""",list(case))
        m=report("browser",case,result[0],result[1:])
        ref=native[case]
        for name in ("peak","wait","plans","arrived","blocked","close_tiles","open_tiles"):
            assert m[name]==ref[name]
        assert abs(m["separation"]-ref["separation"])<.025
        assert abs(m["last"]-ref["last"])<.45*ref["last"]
    browser.close()
    server.shutdown()
