"""Compare reactive and predictive buffering with concurrent Rapier/Detour work."""
from argparse import ArgumentParser
from array import array
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
from select import select
from subprocess import Popen,PIPE
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import perf_counter
from playwright.sync_api import sync_playwright

folder=Path(__file__).resolve().parents[2]/"target/lockgate"
parser=ArgumentParser()
parser.add_argument("--repeat",type=int,default=2)
parser.add_argument("--slices",type=int,metavar="TICKS",help="compare a single covered job with this checkpoint stride")
parser.add_argument("--bodies",type=int,default=100)
parser.add_argument("--budget-us",type=int,help="compare fixed, guided and replay with --slices as the maximum")
parser.add_argument("--minimum",type=int,default=2)
parser.add_argument("--reserve",type=int,default=1920,help="queued frames to protect")
parser.add_argument("--spike",type=int,default=1024,help="extra Detour queries per tick during bursts")
parser.add_argument("--replay",type=Path,help="verify saved schedules on both hosts")
parser.add_argument("--isolate",type=int,metavar="QUERIES",help="compare guidance and a worker under one heavy step")
parser.add_argument("--reuse",action="store_true",help="also compare repeated jobs in one browser worker")
args=parser.parse_args()
if args.reuse and (not args.isolate or args.repeat<2):
    parser.error("--reuse requires --isolate and at least two repetitions")
if args.isolate is not None:
    if args.replay or not args.budget_us or not 2049<=args.isolate<=131072:
        parser.error("--isolate requires 2049–131072 probes and --budget-us, without replay")
saved={}
if args.replay:
    saved=json.loads(args.replay.read_text())
    try:
        args.bodies=saved["bodies"]
        args.minimum,args.slices,args.reserve,args.budget_us,args.spike=saved["policy"]
        if not all(type(v) is int for v in [args.bodies,*saved["policy"]]):
            parser.error("invalid checkpoint configuration")
        for host in ("native","browser"):
            t=saved[host]["ticks"]
            if not (isinstance(t,list) and 2<=len(t)<=1000 and
                    all(type(v) is int and 0<v<1000 for v in t) and
                    all(args.minimum<=b-a<=args.slices for a,b in zip([0]+t[1:],t[1:])) and
                    0<=t[0]-t[-1]<args.slices and len(saved[host]["summary"])==18 and
                    t[0]==saved[host]["summary"][2]):
                parser.error("invalid replay for "+host)
    except (KeyError,TypeError,ValueError):
        parser.error("incomplete replay")
if args.budget_us is not None:
    if not (args.slices and 1<=args.minimum<=args.slices and 0<=args.reserve<=2880 and
            0<args.budget_us<=1000000 and 0<=args.spike<=2048):
        parser.error("require 1 <= minimum <= slices, 0–2880 reserve, 1–1000000 us and 0–2048 spike queries")
    policy=[args.minimum,args.slices,args.reserve,args.budget_us,args.isolate or args.spike]
    if not args.replay:
        saved=dict(bodies=args.bodies,policy=policy)
if args.slices is not None and not (1<=args.slices<=32 and 50<=args.bodies<=200):
    parser.error("use a stride of 1–32 ticks and 50–200 bodies")
if args.repeat<1:
    parser.error("repeat must be positive")

# Spatial gravel from the native Blood demo, single-frame clicks around
# the jobs and a unique nonzero sequence number on the second channel.
pcm=array("f",(folder/"scripted.pcm").read_bytes()[:144000*8])
assert len(pcm)==288000 and any(pcm[::2])
for i in range(144000):
    pcm[2*i+1]=(i+1)/1048576
    if i%28800 in (16*960-1,17*960,20*960):
        pcm[2*i]=.875
(folder/"load.pcm").write_bytes(pcm.tobytes())
cases=[False,True]*args.repeat
if args.slices:
    cases=[mode for i in range(args.repeat) for mode in ([0,args.slices] if i%2==0 else [args.slices,0])]

if args.budget_us:
    cases=["replay"] if args.replay else [
        mode for i in range(args.repeat) for mode in
        (["fixed","guided","replay"] if i%2==0 else ["guided","replay","fixed"])]

if args.isolate:
    cases=[mode for i in range(args.repeat) for mode in
           (["guided","worker"] if i%2==0 else ["worker","guided"])]

def options(host,case):
    if case=="fixed":
        return [args.slices,*policy[1:]]
    if case=="replay":
        return [*policy,*saved[host]["ticks"]]
    return policy

def compare(report,case,oracle,host):
    summary=report.pop("summary")
    assert summary[0]==summary[17]==args.bodies and summary[5]>0 and summary[9]>0
    assert not oracle or summary==oracle, (summary,oracle)
    if case=="worker":
        assert report["checks"]==0
    elif args.budget_us:
        ticks=report.pop("schedule")
        terminal=ticks[0]
        lengths=[b-a for a,b in zip([0]+ticks[1:],ticks[1:])]
        assert terminal==summary[2] and len(lengths)==report["checks"]
        assert min(lengths)>=options(host,case)[0] and max(lengths)<=args.slices
        assert 0<=terminal-ticks[-1]<args.slices
        if case=="guided":
            saved[host]=dict(ticks=ticks,summary=summary)
        if case=="replay":
            assert saved[host]==dict(ticks=ticks,summary=summary)
        report["minSteps"]=min(lengths)
        report["maxSteps"]=max(lengths)
        report["probes"]=args.spike*sum(48<=t%96<52 for t in range(terminal+1))
    else:
        assert report["checks"]==(int(summary[2])//case if case else 0)
    if args.isolate:
        report["probes"]=args.isolate
    report["queries"]=summary[9]
    report["jobQps"]=round(summary[9]*1000/report["jobs"][0])
    return summary

def isolated(lib,cancel=False):
    setup=perf_counter()
    with Popen([sys.executable,Path(__file__).with_name("job.py").resolve(),str(args.bodies),str(args.isolate)],
               cwd=folder,stdin=PIPE,stdout=PIPE,bufsize=0) as child:
        try:
            def expect(line):
                assert select([child.stdout],[],[],15)[0] and child.stdout.readline()==line
            expect(b"ready\n")
            start=perf_counter()
            if cancel:
                child.stdin.write(bytes([1]))
                expect(b"started\n")
                child.kill()
                assert child.communicate(timeout=5)[0]==b""
                return
            feed=lib.lockgate_feed
            feed.argtypes=[c.c_int,c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t]
            feed.restype=c.c_bool
            metrics=(c.c_float*2)()
            assert feed(child.stdin.fileno(),pcm.buffer_info()[0],len(pcm),metrics,2)
            expect(b"started\n")
            data=child.communicate(timeout=15)[0]
            assert child.returncode==0 and len(data)<1024 and metrics[1]<=7680
            return dict(**json.loads(data),meanMs=metrics[0],peak=metrics[1],checks=0,
                        setupMs=(start-setup)*1000,totalMs=(perf_counter()-start)*1000)
        finally:
            if child.poll() is None:
                child.kill()

def native():
    with TemporaryDirectory() as work:
        disk=Path(work)/"capture.raw"
        os.environ.update(SDL_AUDIODRIVER="disk",SDL_DISKAUDIOFILE=str(disk))
        lib=c.CDLL(str(folder/"run.so"))
        run=lib.lockgate_load
        run.argtypes=[c.c_bool,c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t]
        run.restype=c.c_bool
        oracle=None
        if args.slices:
            run=lib.lockgate_batch
            run.argtypes=[c.c_uint32]*3+[c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t]
            run.restype=c.c_bool
            stage=(c.c_float*23)(*([-1]*23))
            if args.budget_us:
                run=lib.lockgate_timed
                run.argtypes=[c.c_uint32]*2+[c.c_void_p,c.c_size_t]*4
                run.restype=c.c_bool
                ticks=(c.c_uint32*1000)()
                def timed(config,cancel):
                    c.memset(ticks,255,c.sizeof(ticks))
                    values=(c.c_uint32*len(config))(*config)
                    return run(args.bodies,cancel,pcm.buffer_info()[0],len(pcm),values,len(values),
                               ticks,len(ticks),stage,23)
                for config,cancel in [([*policy,500,4,4],0),([*policy,999],0),
                                      (options("native","replay" if args.replay else "guided"),1)]:
                    assert not timed(config,cancel)
                    assert list(ticks)==[0xffffffff]*1000 and list(stage)==[-1]*23
            else:
                assert not run(args.bodies,args.slices,args.slices*2,pcm.buffer_info()[0],len(pcm),stage,23)
            assert list(stage)==[-1]*23
            disk.unlink()
        if args.isolate:
            isolated(lib,True)
        for guard in cases:
            if guard=="worker":
                report=isolated(lib)
                oracle=compare(report,guard,oracle,"native")
            elif args.slices:
                start=perf_counter()
                if args.budget_us:
                    assert timed(options("native",guard),0)
                else:
                    assert run(args.bodies,guard,0,pcm.buffer_info()[0],len(pcm),stage,23)
                report=dict(summary=list(stage[:18]),meanMs=stage[18],peak=stage[19],jobs=[stage[20]],
                            longest=stage[21],checks=stage[22],totalMs=(perf_counter()-start)*1000)
                if args.budget_us:
                    end=1+int(stage[22])
                    report["schedule"]=list(ticks[:end])
                    assert not any(ticks[end:])
                oracle=compare(report,guard,oracle,"native")
                assert stage[19]<=7680
            else:
                metrics=(c.c_float*8)()
                assert run(guard,pcm.buffer_info()[0],len(pcm),metrics,8)
                assert metrics[5]<=7680 and metrics[7]>=5
                report=dict(jobs=list(metrics[:5]),runs=metrics[7],peak=metrics[5],meanMs=metrics[6])
            capture=disk.read_bytes()
            disk.unlink()
            pos=0
            gaps={}
            expected=pcm.tobytes()
            for at in range(0,len(capture),8):
                frame=capture[at:at+8]
                if frame==bytes(8):
                    if 0<pos<len(expected):
                        gaps[pos//8]=gaps.get(pos//8,0)+1
                    continue
                assert frame==expected[pos:pos+8],("Unexpected PCM",pos//8)
                pos+=8
            assert pos==len(expected)
            print("SDL disk",guard,dict(report,underruns=sum(gaps.values()),gaps=gaps),flush=True)

def web():
    handler=partial(SimpleHTTPRequestHandler,directory=folder)
    with ThreadingHTTPServer(("127.0.0.1",0),handler) as server, sync_playwright() as runner:
        Thread(target=server.serve_forever,daemon=True).start()
        browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
        page=browser.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
        oracle=None
        if args.slices:
            cancelled=page.evaluate("""async ([count,stride,options])=>{
                const abort=new AbortController();let seen=0;
                return (await import('./load.mjs')).trial(false,{
                    count,stride,options,signal:abort.signal,
                    onCheckpoint(){if(++seen===2)abort.abort()}
                });
            }""",[args.bodies,args.slices,options("browser","replay" if args.replay else "guided") if args.budget_us else None])
            assert cancelled["cancelled"] and cancelled["checks"]==2 and not cancelled["pending"]
            print("Browser cancellation",cancelled,flush=True)
        if args.isolate:
            lifecycle=page.evaluate("""async ([count,spike])=>
                (await import('./check-jobs.mjs')).checkJobs(count,spike)""",[args.bodies,args.isolate])
            print("Browser lifecycle",lifecycle["stats"],flush=True)
            oracle=lifecycle["summary"]
        trials=cases
        if args.reuse:
            page.evaluate("async ()=>{window.session=(await import('./jobs.mjs')).createJobs()}")
            trials=[case for i in range(args.repeat) for case in
                    (["guided","worker","reuse"] if i%2==0 else ["reuse","worker","guided"])]
        reused=0
        for guard in trials:
            batch=dict(stride=guard,count=args.bodies) if args.slices else None
            if args.budget_us:
                batch=dict(stride=args.slices,count=args.bodies,options=options("browser",guard))
            if guard in ("worker","reuse"):
                batch=dict(isolated=True,count=args.bodies,spike=args.isolate)
            report=page.evaluate("""async ([g,b,reuse])=>{
                if(reuse)b.session=window.session;
                return (await import('./load.mjs')).trial(g,b);
            }""",[guard==0 if batch else guard,batch,guard=="reuse"])
            if batch:
                oracle=compare(report,"worker" if guard=="reuse" else guard,oracle,"browser")
                if guard in ("worker","reuse"):
                    assert report["cold"]==(report["id"]==1)
                    if guard=="reuse":
                        reused+=1
                    assert report["id"]==(reused if guard=="reuse" else 1)
            print(browser.version,guard,report,flush=True)
        if args.reuse:
            stats=page.evaluate("()=>{session.close();return session.stats()}")
            assert reused==args.repeat and stats==dict(closed=True,launches=1,retired=1,stale=0,pending=None)
            print("Reused worker",stats)
        browser.close()
        server.shutdown()

native()
web()
if args.budget_us and not args.replay and not args.isolate:
    temp=folder/"checkpoints.json.tmp"
    temp.write_text(json.dumps(saved,indent=2))
    temp.replace(folder/"checkpoints.json")
