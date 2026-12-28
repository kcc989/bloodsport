"""Compare fixed-depth producers with fresh simulation workers."""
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
args=parser.parse_args()
if args.repeat<1:
    parser.error("repeat must be positive")

prepare(folder)
handler=partial(SimpleHTTPRequestHandler,directory=folder)
with ThreadingHTTPServer(("127.0.0.1",0),handler) as server, sync_playwright() as runner:
    Thread(target=server.serve_forever,daemon=True).start()
    browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
    page=browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
    page.evaluate("async()=>{window.proof=await import('./isolation.mjs')}")
    reference=json.loads((Path(__file__).parent/"checkpoints-200.json").read_text())["browser"]["summary"]
    for cycle in range(args.repeat):
        for stall in [0,110]:
            for depth in [1920,3840]:
                for isolated in [False,True][::1 if cycle%2==0 else -1]:
                    case=dict(isolated=isolated,stall=stall,depth=depth)
                    r=page.evaluate("caseData=>proof.trial(caseData)",case)
                    summary=r.pop("summary")
                    assert reference==summary and r["peakMs"]<=depth/48
                    print(json.dumps(dict(**case,**r)),flush=True)
    page.evaluate("()=>proof.close()")
    browser.close()
    server.shutdown()
