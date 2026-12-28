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
        page.wait_for_function("!!window.host")
        assert page.evaluate("host.confine(true)") == -2
        page.click("canvas")
        page.wait_for_function("host.pointerState()===2",timeout=4000)
        page.mouse.move(180,145)
        page.wait_for_function("events.some(e=>e[0]===8)",timeout=3000)
        page.evaluate('document.querySelector("canvas").style.width="230px"')
        page.wait_for_function("events.some(e=>e[0]===6 && e[1]===230)")
        assert page.evaluate("host.pointerState()") == 2
        page.keyboard.press("m")
        page.wait_for_function("host.pointerState()===0")
        assert page.evaluate("events.filter(e=>e[0]===19).map(e=>e[1])") == [1,0]
        # Keep the exit acknowledgement pending past the menu switch.
        page.evaluate("""async () => {
          const canvas=document.querySelector("canvas");
          let owner=canvas;
          Object.defineProperty(document,"pointerLockElement",{get:()=>owner,configurable:true});
          document.exitPointerLock=()=>{};
          document.dispatchEvent(new Event("pointerlockchange"));
          host.release();
          if(host.pointerState()!==4 || await host.capture()) throw Error("reacquired during exit");
          const n=events.length;
          canvas.dispatchEvent(new PointerEvent("pointermove",{movementX:7}));
          if(events.length!==n) throw Error("stale movement");
          owner=null;
          document.dispatchEvent(new Event("pointerlockchange"));
          canvas.dispatchEvent(new PointerEvent("pointermove",{clientX:12}));
          if(events.at(-1)[0]!==3 || host.pointerState()!==0) throw Error("menu motion");
          delete document.pointerLockElement;
          delete document.exitPointerLock;
          host();
          if(host.confine(true)!==-4) throw Error("detached");
        }""")
        print("Chromium pointer lock, relative motion, resize, WASM menu release and delayed exit passed")
        browser.close()
    server.shutdown()
