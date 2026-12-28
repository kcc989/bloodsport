"""Check live stamped controls against native Blood and captured worklet PCM."""
from argparse import ArgumentParser
from array import array
from base64 import b64decode
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import shutil
from threading import Thread
from playwright.sync_api import sync_playwright

folder=Path(__file__).resolve().parents[2]/"target/lockgate"
parser=ArgumentParser()
parser.add_argument("--repeat",type=int,default=4)
parser.add_argument("--lanes",action="store_true",help="compare buffered fallback with direct transients")
args=parser.parse_args()
if args.repeat<1:
    parser.error("repeat must be positive")

lib=c.CDLL(str(folder/"run.so"))
render=lib.lockgate_control_span
render.argtypes=[c.c_float]*3+[c.c_bool,c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t]
render.restype=c.c_bool
if args.lanes:
    mix=lib.lockgate_cue
    mix.argtypes=[c.c_void_p,c.c_size_t]
    mix.restype=c.c_int
frames=144000
mono=array("f",(folder/"scripted.pcm").read_bytes())[:frames*2:2]
trace=array("f",(folder/"native.bin").read_bytes())
reference=json.loads((Path(__file__).parent/"checkpoints-200.json").read_text())["browser"]["summary"]

def verify(r,case):
    assert r.pop("summary")==reference and r["peak"]==4
    assert r["stats"]["consumed"]==frames and r["stats"]["discarded"]==960
    records=sorted(r["receipts"],key=lambda x:x["id"])
    assert [v["status"] for v in records[:5]]==["cancelled"]*4+["stale"]
    assert len(records)==len(r["commands"])==17
    events=[]
    for n,event in enumerate(records[5:],1):
        command=r["commands"][4+n]
        assert command.items()<=event.items()
        assert event["late"]==case["late"] and event["generation"]==2
        assert event["hold"]==(case["stall"] if n%3==0 else 0)
        tick=n*10
        at=(tick-1)*20+5*(n%4)
        assert abs(trace[at]-event["x"])<.01 and abs(trace[at+2]-event["z"])<.01
        target=(tick+(3 if n%2 else 6))*960+137
        assert event["tick"]==tick and event["target"]==target and event["level"]==(1 if n%2 else .5)
        cursor=event["cursor"]
        assert cursor%960==0 and cursor>=tick*960+case["depth"]
        mode="exact" if cursor<=target else "late" if case["late"]=="next" else "dropped"
        assert event["status"]==mode
        if mode=="dropped":
            assert event["applied"] is None
            continue
        applied=max(cursor,target)
        assert event["applied"]==applied
        events.append((applied,event))
    clicks=[at for at,_ in events]
    if args.lanes:
        assert all(e["bus"]==case["route"] for e in records[5:])
    if case["route"]=="direct":
        assert len(r["cues"])==12
        clicks=[]
        for event,receipt in zip(records[5:],r["cues"]):
            assert receipt["id"]==event["id"]
            cursor,target=receipt["received"],event["target"]
            status="exact" if cursor<=target else "late" if case["late"]=="next" else "dropped"
            assert status==receipt["status"]
            if status=="dropped":
                assert receipt["applied"] is None and receipt["played"]==0
            else:
                assert receipt["applied"]==max(cursor,target) and receipt["played"]==3
                clicks.append(max(cursor,target))
    else:
        assert not r["cues"]
    expected=[[at,at+sum(g for start,g in r["gaps"] if start<=at)] for at in clicks]
    assert expected==r["onsets"]
    # Replay only accepted controls using the native ABI. Partition spans
    # independently of the producer's block boundaries.
    out=array("f",[0.0])*(2*frames)
    active=dict(x=4,z=5,level=.5)
    start=0
    for end,event in events+[(frames,None)]:
        assert start<end
        for pos in range(start,end,701):
            size=min(end-pos,701)
            assert render(active["x"],active["z"],active["level"],not args.lanes and pos==start and start>0,
                          mono.buffer_info()[0]+4*pos,size,out.buffer_info()[0]+8*pos,2*size)
        active=event
        start=end
    if args.lanes:
        r["clipped"]=0
        for at in clicks:
            assert at+3<=frames
            clipped=mix(out.buffer_info()[0]+8*at,6)
            assert 0<=clipped<=6
            r["clipped"]+=clipped
    capture=b64decode(r.pop("pcm"))
    assert len(capture)==frames*8
    if capture!=out.tobytes():
        byte=next(i for i,(a,b) in enumerate(zip(capture,out.tobytes())) if a!=b)
        raise AssertionError(f"Native mismatch at frame {byte//8}, channel {byte%8//4}")
    r.pop("commands")

handler=partial(SimpleHTTPRequestHandler,directory=folder)
with ThreadingHTTPServer(("127.0.0.1",0),handler) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
    page=browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
    page.evaluate("async()=>{window.proof=await import('./controls.mjs')}")
    for cycle in range(args.repeat):
        for stall in [0,110]:
            for late in ["next","drop"]:
                for depth in [1920,3840][::1 if cycle%2==0 else -1]:
                    routes=["buffered","direct"] if args.lanes else ["original"]
                    for route in routes[::1 if cycle%2==0 else -1]:
                        case=dict(route=route,depth=depth,stall=stall,late=late)
                        r=page.evaluate("caseData=>proof.trial(caseData)",case)
                        verify(r,case)
                        print(json.dumps(dict(**case,**r)),flush=True)
    browser.close()
    server.shutdown()
