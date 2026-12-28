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
from playwright.sync_api import sync_playwright

folder=Path(__file__).resolve().parents[2]/"target/lockgate"
parser=ArgumentParser()
parser.add_argument("--repeat",type=int,default=2)
args=parser.parse_args()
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

def native():
    with TemporaryDirectory() as work:
        disk=Path(work)/"capture.raw"
        os.environ.update(SDL_AUDIODRIVER="disk",SDL_DISKAUDIOFILE=str(disk))
        run=c.CDLL(str(folder/"run.so")).lockgate_load
        run.argtypes=[c.c_bool,c.c_void_p,c.c_size_t,c.c_void_p,c.c_size_t]
        run.restype=c.c_bool
        for guard in cases:
            metrics=(c.c_float*8)()
            assert run(guard,pcm.buffer_info()[0],len(pcm),metrics,8)
            assert metrics[5]<=7680 and metrics[7]>=5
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
            print("SDL disk",guard,dict(jobs=list(metrics[:5]),runs=metrics[7],peak=metrics[5],
                  meanMs=metrics[6],underruns=sum(gaps.values()),gaps=gaps),flush=True)

def web():
    handler=partial(SimpleHTTPRequestHandler,directory=folder)
    with ThreadingHTTPServer(("127.0.0.1",0),handler) as server, sync_playwright() as runner:
        Thread(target=server.serve_forever,daemon=True).start()
        browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
        page=browser.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
        for guard in cases:
            report=page.evaluate("async g=>(await import('./load.mjs')).trial(g)",guard)
            print(browser.version,guard,report,flush=True)
        browser.close()
        server.shutdown()

native()
web()
