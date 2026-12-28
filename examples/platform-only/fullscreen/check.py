if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from threading import Thread
from playwright.sync_api import sync_playwright

with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory="public")) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"))
        page=browser.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        page.wait_for_function("!!window.views")
        page.click("canvas:first-of-type")
        page.keyboard.press("f")
        page.wait_for_function("views[0].metrics()[10]===1 && document.querySelector('output').value==='1'")
        assert page.evaluate("views[1].requestFullscreen(true)")==-5
        assert page.evaluate("views[1].fullscreen(true)")==-1
        assert page.evaluate("views[0].metrics()[10]") == 1
        page.keyboard.press("f")
        page.wait_for_function("views[0].metrics()[10]===0 && document.querySelector('output').value==='1'")
        page.click("canvas:last-of-type")
        page.keyboard.press("f")
        page.wait_for_function("views[1].metrics()[10]===1 && document.querySelector('output').value==='1'")
        page.evaluate("views[1]()")
        page.wait_for_function("!document.fullscreenElement")
        assert page.evaluate("views[1].requestFullscreen(true)")==-4
        page.click("canvas:first-of-type")
        page.keyboard.press("f")
        page.wait_for_function("views[0].metrics()[10]===1 && document.querySelector('output').value==='1'")
        # External exit followed by another caller's request on the same canvas.
        page.evaluate("document.exitFullscreen()")
        page.wait_for_function("!document.fullscreenElement")
        page.evaluate("document.querySelector('canvas').requestFullscreen()")
        assert page.evaluate("views[0].requestFullscreen(false)")==-5
        page.evaluate("views[0]()")
        assert page.evaluate("!!document.fullscreenElement")
        page.evaluate("document.exitFullscreen()")
        # Deterministic failure injection to hold the request across detach.
        page.evaluate("""async () => {
          const {attach}=await import("./host.js");
          const [a,b]=document.querySelectorAll("canvas");
          const first=attach(a,()=>{}),second=attach(b,()=>{});
          let grant,exits=0,current=null;
          Object.defineProperty(document,"fullscreenElement",{configurable:true,get:()=>current});
          document.exitFullscreen=async()=>{current=null;exits++};
          a.requestFullscreen=()=>new Promise(resolve=>grant=()=>{current=a;resolve()});
          const pending=first.requestFullscreen(true);
          if(await second.requestFullscreen(true)!==-5 || await first.requestFullscreen(false)!==-5)
            throw Error("overlapping transition");
          first();
          grant();
          if(await pending!==-4 || exits!==1 || current) throw Error("late grant");
          b.requestFullscreen=async()=>{throw new DOMException("","NotAllowedError")};
          if(await second.requestFullscreen(true)!==-1) throw Error("denial");
          second();
        }""")
        print("Chromium fullscreen ownership, contention, handoff, external re-entry and late grant passed")
        browser.close()
    server.shutdown()
