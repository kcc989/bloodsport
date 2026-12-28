"""Alternate route spikes and live mesh replacements, with a monitored PCM stream per job."""
from argparse import ArgumentParser
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import shutil
from statistics import median
from threading import Thread
from time import perf_counter
from playwright.sync_api import sync_playwright
from load_pcm import prepare
from worker_heap import heap,retired

folder=Path(__file__).resolve().parents[2]/"target/lockgate"
parser=ArgumentParser()
parser.add_argument("--cycles",type=int,default=8,help="retained cycles of six jobs, plus one cycle of fresh workers")
parser.add_argument("--stall-ms",type=int,default=0,help="five page-side compute bursts per stream, 0–200 ms")
args=parser.parse_args()
cycles=args.cycles
if not 0<=args.stall_ms<=200:
    parser.error("invalid stall duration")
if cycles<2:
    parser.error("need at least two cycles")
cases=[(50,False),(200,True),(100,False),(50,True),(200,False),(100,True)]
spike=16384

def stable(values):
    # Exclude only wall-clock rebuild microseconds.
    return [x for i,x in enumerate(values) if i not in (20,24)]

def verify(case,s):
    n,topology=case
    assert len(s)==(42 if topology else 18) and s[0]==s[17]==n
    assert s[5]>0 and s[9]>0 and s[12]==4
    if topology:
        assert s[18:20]==s[26:28]==[2,2] and s[22:24]==[6,2]
        assert s[21]==s[25]==1 and s[35]==2
        assert s[28]==s[29]+s[40]+s[41] and 0<s[29]<s[28]

def native():
    lib=c.CDLL(str(folder/"run.so"))
    refs={}
    for case in cases*2:
        count,topology=case
        run=lib.lockgate_works if topology else lib.lockgate_job
        args=[0,count,4,3] if topology else [0,count,spike]
        run.argtypes=[c.c_uint32]*len(args)+[c.c_void_p,c.c_size_t]
        run.restype=c.c_bool
        out=(c.c_float*(42 if topology else 18))()
        start=perf_counter()
        assert run(*args,out,len(out))
        print("native",case,round(1000*(perf_counter()-start),2),"ms",out[9],"queries",flush=True)
        verify(case,list(out))
        assert stable(refs.setdefault(case,list(out)))==stable(out)
    return refs

def soak(page,cdp,refs):
    expected={}
    rows=[]
    page.evaluate("""async ()=>{
      window.retained=(await import('./jobs.mjs')).createJobs();
      window.producer=await (await import('./load.mjs')).createProducer();
    }""")
    main=page.context.new_cdp_session(page)
    def snapshot(cycle):
        print("page",cycle,page.evaluate("producer.memoryBytes()"),main.send("Runtime.getHeapUsage"),flush=True)
        print("heap",cycle,json.dumps(heap(page,cdp)[0]),flush=True)
    for cycle in range(cycles+1):
        if cycle==1+cycles//2:
            page.evaluate("""async ()=>{
              const abort=new AbortController();
              const job=await retained.prepare({count:200,topology:true,signal:abort.signal,
                onStarted(){abort.abort()}});
              const r=await job.start();
              if(!r.cancelled || r.summary || retained.stats().pending)throw Error("Abort failed");
            }""")
            retired(page,cdp)
        for index,case in enumerate(cases):
            n,topology=case
            batch=dict(isolated=True,count=n,topology=topology)
            if cycle and args.stall_ms:
                batch.update(stallMs=args.stall_ms,advance=cycle%2==0)
            if not topology:
                batch["spike"]=spike
            report=page.evaluate("""async ([cycle,batch])=>{
              if(!cycle)window.fresh=(await import('./jobs.mjs')).createJobs();
              return producer.play({...batch,session:cycle?retained:fresh});
            }""",[cycle,batch])
            if not cycle:
                if index==len(cases)-1:
                    snapshot(cycle)
                fresh=page.evaluate("()=>{fresh.close();return fresh.stats()}")
                retired(page,cdp)
                assert fresh["retired"]==fresh["launches"]==1 and not fresh["pending"]
            values=report.pop("summary")
            verify(case,values)
            assert stable(values)==expected.setdefault(case,stable(values)),(case,values)
            ref=refs[case]
            assert abs(values[4]-ref[4])<.025 and abs(values[2]-ref[2])<.45*ref[2]
            assert report["cold"]==(not cycle or (not index and cycle in (1,1+cycles//2)))
            row=dict(cycle=cycle,count=n,topology=topology,queries=values[9],ms=report["jobs"][0],
                     **{k:report[k] for k in ("id","cold","bytes","setupMs","meanMs","consumed","underruns","gaps")})
            if "stalls" in report:
                row.update(stalls=report["stalls"],advance=batch["advance"])
            rows.append(row)
            print(json.dumps(row),flush=True)
        if cycle:
            snapshot(cycle)
    main.detach()
    stats=page.evaluate("()=>{producer.close();retained.close();return retained.stats()}")
    retired(page,cdp)
    assert stats==dict(closed=True,launches=2,retired=2,stale=0,pending=None)
    print("closed",stats)
    if args.stall_ms:
        for advance in (False,True):
            trials=[r for r in rows if r.get("advance")==advance]
            bursts=[s for r in trials for s in r["stalls"]]
            matched=sum(s["silence"] for s in bursts)
            print("advance",advance,"bursts",len(bursts),"median queued ms",median(s["queued"]/48 for s in bursts),
                  "median wall ms",median(s["ms"] for s in bursts),
                  "at burst boundaries",matched,"elsewhere",sum(r["underruns"] for r in trials)-matched)
    for name,group in [("fresh",rows[:6]),("first", [r for r in rows[6:] if r["cold"]]),
                       ("warm",[r for r in rows[6:] if not r["cold"]]),("retained",rows[6:])]:
        ms=sum(r["ms"] for r in group)
        print(name,len(group),"median setup ms",median(r["setupMs"] for r in group),
              "route queries/s",round(sum(r["queries"] for r in group)*1000/ms),
              "inserted frames",sum(r["underruns"] for r in group))

prepare(folder)
refs=native()
with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=folder)) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
    page=browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
    print(browser.version)
    try:
        soak(page,browser.new_browser_cdp_session(),refs)
    finally:
        browser.close()
        server.shutdown()
