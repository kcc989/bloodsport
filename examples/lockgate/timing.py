"""Correlate enqueue, worklet arrival, consumption, monitor gaps and the context clock."""
from argparse import ArgumentParser
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import shutil
from threading import Thread
from playwright.sync_api import sync_playwright
from load_pcm import prepare

folder=Path(__file__).resolve().parents[2]/"target/lockgate"
parser=ArgumentParser()
parser.add_argument("--repeat",type=int,default=4)
parser.add_argument("--fresh",action="store_true",help="repeat the original six fresh-worker soak cases without deliberate stalls")
parser.add_argument("--raw",action="store_true",help="include all 150 block records in each JSON line")
args=parser.parse_args()
if args.repeat<1:
    parser.error("repeat must be positive")

def diagnose(report):
    t=report["timeline"]
    events=[]
    for i,(a,b) in enumerate(zip(t,t[1:]),1):
        due=a["firstFrame"]+a["frames"]
        gap=b["firstFrame"]-due
        if not gap:
            continue
        # Compare only timestamps in the same clock domain. A late
        # enqueue can be followed by additional transport delay.
        sent=b["enqueueFrame"]-due
        arrival=b["arrivalFrame"]-due
        overlaps=any(start<b["wallMs"] and start+ms>a["wallMs"] for start,ms in report["tasks"])
        events.append(dict(block=i,silence=gap,enqueueLate=sent,postedLate=b["postedFrame"]-due,
            arrivalLate=arrival,wallIntervalMs=b["wallMs"]-a["wallMs"],
            contextIntervalFrames=b["enqueueFrame"]-a["enqueueFrame"],
            ackAge=b["enqueueFrame"]-b["ackEnd"],pending=b["pendingBefore"],longTask=overlaps))
    assert sum(e["silence"] for e in events)==report["underruns"]
    report["events"]=events
    report["maxTransit"]=max(b["arrivalFrame"]-b["postedFrame"] for b in t)
    report["inversions"]=sum(b["arrivalFrame"]<b["enqueueFrame"] for b in t)
    if not args.raw:
        report.pop("timeline")

prepare(folder)
handler=partial(SimpleHTTPRequestHandler,directory=folder)
with ThreadingHTTPServer(("127.0.0.1",0),handler) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
    page=browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
    page.evaluate("""async ()=>{
      window.session=(await import('./jobs.mjs')).createJobs();
      window.producer=await (await import('./load.mjs')).createProducer();
    }""")
    refs={}
    for k in range(args.repeat):
        cases=[(4,0,False,0),(2,0,False,0),(2,0,False,2),
               (4,110,False,0),(4,110,False,2),(4,110,True,0)]
        if args.fresh:
            trials=[(n,topo,4,0,False,0) for n,topo in
                    [(50,False),(200,True),(100,False),(50,True),(200,False),(100,True)]]
        else:
            trials=[(200,False,*case) for case in cases[::1 if k%2==0 else -1]]
        for count,topology,floor,stall,advance,extra in trials:
            config=dict(count=count,topology=topology,isolated=True,trace=True,
                        floor=floor,stallMs=stall,advance=advance,catchUp=extra,fresh=args.fresh)
            if not topology:
                config["spike"]=16384
            r=page.evaluate("""async batch=>{
              const tasks=[];
              const record=entries=>{
                for(const e of entries)if(tasks.length<100)tasks.push([e.startTime,e.duration]);
              };
              const observer=new PerformanceObserver(list=>record(list.getEntries()));
              observer.observe({type:'longtask'});
              try{
                const result=await producer.play({...batch,session:batch.fresh?undefined:session});
                record(observer.takeRecords());
                return {...result,tasks};
              }finally{observer.disconnect()}
            }""",config)
            stable=[v for i,v in enumerate(r["summary"]) if i not in (20,24)]
            assert refs.setdefault((count,topology),stable)==stable
            assert r["consumed"]==144000 and r["peak"]<=7680
            if args.fresh:
                assert r["cold"] and r["id"]==1
            diagnose(r)
            print(json.dumps(dict(count=count,topology=topology,floor=floor,stall=stall,advance=advance,extra=extra,**r)),flush=True)
    page.evaluate("()=>{producer.close();session.close()}")
    browser.close()
    server.shutdown()
