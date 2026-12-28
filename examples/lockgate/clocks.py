"""Measure source and context clock alignment across intentional underruns."""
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
args=parser.parse_args()
if args.repeat<1:
    parser.error("repeat must be positive")

lib=c.CDLL(str(folder/"run.so"))
mix=lib.lockgate_cue
mix.argtypes=[c.c_void_p,c.c_size_t]
mix.restype=c.c_int
source=array("f",(folder/"scripted.pcm").read_bytes())
reference=json.loads((Path(__file__).parent/"checkpoints-200.json").read_text())["browser"]["summary"]

def verify(r,depth):
    assert r.pop("summary")==reference
    gap=r["stats"]["underruns"]
    start=r["start"]
    assert r["stats"]["consumed"]==2*depth
    assert r["onsets"]==[-129,depth+137,depth+137+gap,2*depth+38400]
    for i,(cue,offset) in enumerate(zip(r["cues"],r["onsets"],strict=True)):
        target=depth+137 if i==2 else start+offset
        assert cue["clock"]==("source" if i==2 else "context")
        assert cue["status"]=="exact" and cue["id"]==i and cue["played"]==3
        assert cue["received"]<=target and cue["applied"]==target
        assert cue["renderFrame"]==start+offset
    out=array("f",[0.0])*((2*depth+48000)*2)
    for i in range(2*depth):
        at=(256+i+(gap if i>=depth else 0))*2
        out[at]=source[2*i]*.25
        out[at+1]=(i+1)/1048576
    for onset in r["onsets"]:
        assert mix(out.buffer_info()[0]+8*(onset+256),6)>=0
    assert b64decode(r.pop("pcm"))==out.tobytes()

handler=partial(SimpleHTTPRequestHandler,directory=folder)
with ThreadingHTTPServer(("127.0.0.1",0),handler) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
    page=browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
    page.evaluate("async()=>{window.proof=await import('./clocks.mjs')}")
    for cycle in range(args.repeat):
        for depth in [1920,3840][::1 if cycle%2==0 else -1]:
            case=dict(depth=depth,hold=110)
            r=page.evaluate("caseData=>proof.trial(caseData)",case)
            verify(r,depth)
            print(json.dumps(dict(**case,**r)),flush=True)
    browser.close()
    server.shutdown()
