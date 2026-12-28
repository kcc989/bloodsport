if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import os
from threading import Thread
from playwright.sync_api import sync_playwright
import subprocess

def native(data):
    lines=subprocess.check_output(["./probe","replay"],input=data).splitlines()
    return [list(map(int,line.split())) for line in lines]

recording=Path("native.bsir").read_bytes()
expected=native(recording)
assert len(expected)==12 and [e[0] for e in expected]==[0,1,2,2,0,0,1,2,2,0,1,0],expected
assert expected[3]==[2,0,64,4096,16384,0,8192]
assert expected[8]==[2,32,32,4096,4096,4096,0]
with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory="public")) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"))
        page=browser.new_page(has_touch=True,is_mobile=True,device_scale_factor=2,viewport={"width":390,"height":640})
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        page.wait_for_function("!!window.demo")
        assert page.evaluate("data=>demo.replay(data)",list(recording))==expected
        page.touchscreen.tap(60,60)
        page.wait_for_function("demo.count()>=2")
        page.evaluate("""() => {
          demo.reset();
          const canvas=document.querySelector("canvas");
          window.finger=(type,id,x,y)=>canvas.dispatchEvent(new PointerEvent("pointer"+type,
            {pointerType:"touch",pointerId:id,clientX:x,clientY:y,bubbles:true}));
          finger("down",7,32,64);finger("down",9,96,64);
          finger("move",7,64,32);finger("move",9,64,160);
        }""")
        print(page.locator("output").inner_text(),page.evaluate("demo.replay(demo.bytes())"))
        assert "Scale 2.00 · Turn 90.0°" in page.locator("output").inner_text()
        page.evaluate("""() => {
          document.querySelector("canvas").style.cssText="width:128px;height:128px";
          finger("move",7,32,16);
          if(demo.count()!==6) throw Error("missing event-time resize");
        }""")
        page.wait_for_function("document.querySelector('canvas').width===128",timeout=4000)
        log=bytes(page.evaluate("""() => {
          finger("move",9,32,80);
          finger("move",7,48,32);finger("move",9,48,96);
          finger("cancel",7,48,32);finger("move",7,80,80);
          finger("down",7,48,32);document.querySelector("canvas").blur();
          return demo.bytes();
        }"""))
        assert native(log)==expected
        assert page.evaluate("demo.replay(demo.bytes())")==expected
        page.evaluate("demo.close()")
        print("12 matching pair snapshots, SDL up / DOM cancel, resized baseline, blur, BSIR both directions")
        browser.close()
    server.shutdown()
