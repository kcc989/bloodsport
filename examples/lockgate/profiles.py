"""Repeat real-time Lockgate playback, alternating fixed queue depths."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread

here=Path(__file__).resolve().parent
folder=here.parents[1]/"target/lockgate"
parser=argparse.ArgumentParser()
parser.add_argument("backend",choices=["browser","sdl"])
parser.add_argument("--pressure",action="store_true",help="compare fixed and adaptive 80 ms under recurring browser stalls")
parser.add_argument("--repeat",type=int,default=3)
args=parser.parse_args()
if args.repeat<1:
    parser.error("repeat must be positive")
if args.pressure and args.backend!="browser":
    parser.error("--pressure requires browser")
cases=(["fixed","balanced"] if args.pressure else ["low","reliable"])*args.repeat

def native():
    expected=(folder/"scripted.pcm").read_bytes()
    assert len(expected)==960000*8
    with TemporaryDirectory() as work:
        path=Path(work)/"disk.raw"
        for profile in cases:
            subprocess.run([sys.executable,here/"live.py","--profile",profile],
                env=dict(os.environ,SDL_AUDIODRIVER="disk",SDL_DISKAUDIOFILE=str(path)),check=True)
            disk=path.read_bytes()
            at=disk.find(expected)
            exact=at>=0 and at%4096==0 and not any(disk[:at]) and not any(disk[at+len(expected):])
            print(profile,"exact",exact,"disk frames",len(disk)//8,flush=True)
            path.unlink()

def web():
    from playwright.sync_api import sync_playwright
    handler=partial(SimpleHTTPRequestHandler,directory=folder)
    with ThreadingHTTPServer(("127.0.0.1",0),handler) as server, sync_playwright() as runner:
        Thread(target=server.serve_forever,daemon=True).start()
        browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
        page=browser.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
        page.evaluate("async()=>{window.player=await import('./live.mjs')}")
        for profile in cases:
            if args.pressure:
                page.select_option("#profile","balanced")
                page.set_checked("#adaptive",profile=="balanced")
                page.evaluate("""()=>{
                  window.stalls=0;
                  player.observe(tick=>{
                    if(tick>=50 && tick<850 && tick%50===0){
                      const until=performance.now()+95;
                      while(performance.now()<until){}
                      stalls++;
                    }
                  });
                }""")
            else:
                page.select_option("#profile",profile)
            page.click("#start")
            page.wait_for_function("player.last?.closed",timeout=45000)
            result=page.evaluate("player.last")
            print(profile,result,flush=True)
            assert result["consumed"]==960000 and result["metrics"][6:8]==[4,4]
            assert result["pending"]==0 and result["gaps"]==result["resumed"]
            if args.pressure:
                assert page.evaluate("stalls") == 16
                assert 3840<=result["peak"]<=(3840 if profile=="fixed" else 7680)
            else:
                assert result["peak"]==(1920 if profile=="low" else 7680)
        browser.close()
        server.shutdown()

if args.backend=="sdl":
    native()
else:
    web()
