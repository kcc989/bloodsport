"""Compare reactive and predictive buffering with concurrent Rapier/Detour work."""
from argparse import ArgumentParser
from array import array
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from threading import Thread
from time import perf_counter
from playwright.sync_api import sync_playwright

folder=Path(__file__).resolve().parents[2]/"target/lockgate"
parser=ArgumentParser()
parser.add_argument("--repeat",type=int,default=2)
parser.add_argument("--slices",type=int,metavar="TICKS",help="compare a single covered job with this checkpoint stride")
parser.add_argument("--bodies",type=int,default=100)
args=parser.parse_args()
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

def compare(report,case,oracle):
    summary=report.pop("summary")
    assert summary[0]==summary[17]==args.bodies and summary[5]>0 and summary[9]>0
    assert not oracle or summary==oracle, (summary,oracle)
    assert report["checks"]==(int(summary[2])//case if case else 0)
    report["queries"]=summary[9]
    report["jobQps"]=round(summary[9]*1000/report["jobs"][0])
    return summary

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
            assert not run(args.bodies,args.slices,args.slices*2,pcm.buffer_info()[0],len(pcm),stage,23)
            assert list(stage)==[-1]*23
            disk.unlink()
        for guard in cases:
            if args.slices:
                start=perf_counter()
                assert run(args.bodies,guard,0,pcm.buffer_info()[0],len(pcm),stage,23)
                report=dict(summary=list(stage[:18]),meanMs=stage[18],peak=stage[19],jobs=[stage[20]],
                            longest=stage[21],checks=stage[22],totalMs=(perf_counter()-start)*1000)
                oracle=compare(report,guard,oracle)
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
            cancelled=page.evaluate("""async ([count,stride])=>{
                const abort=new AbortController();
                return (await import('./load.mjs')).trial(false,{
                    count,stride,signal:abort.signal,
                    onCheckpoint(tick){if(tick===2*stride)abort.abort()}
                });
            }""",[args.bodies,args.slices])
            assert cancelled["cancelled"] and cancelled["checks"]==2 and not cancelled["pending"]
            print("Browser cancellation",cancelled,flush=True)
        for guard in cases:
            batch=dict(stride=guard,count=args.bodies) if args.slices else None
            report=page.evaluate("async ([g,b])=>(await import('./load.mjs')).trial(g,b)",
                                 [guard==0 if batch else guard,batch])
            if batch:
                oracle=compare(report,guard,oracle)
            print(browser.version,guard,report,flush=True)
        browser.close()
        server.shutdown()

native()
web()
