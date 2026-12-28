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
          let owner=null;
          Object.defineProperty(document,"pointerLockElement",{get:()=>owner,configurable:true});
          document.exitPointerLock=()=>{};
          canvas.requestPointerLock=async()=>{
            owner=canvas;
            document.dispatchEvent(new Event("pointerlockchange"));
          };
          if(!await host.capture()) throw Error("simulated acquisition");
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
          delete canvas.requestPointerLock;
          host();
          if(host.confine(true)!==-4) throw Error("detached");
        }""")
        page.evaluate("""async () => {
          const {attach}=await import("./host.js");
          const check=(ok,label)=>{if(!ok) throw Error(label)};
          const a=document.querySelector("canvas");
          const b=document.createElement("canvas");
          b.id="peer"; b.tabIndex=0;
          document.body.appendChild(b);
          const first=attach(a,()=>{},{width:230,height:200,high_dpi:true});
          const peer=window.peer=attach(b,()=>{});
          a.style.setProperty("cursor","crosshair","important");
          b.style.cursor="wait";
          check(first.hideCursor(true)===1 && peer.hideCursor(false)===1,"visibility");
          b.focus();
          a.style.width="190px";
          const dpr=Object.getOwnPropertyDescriptor(window,"devicePixelRatio");
          Object.defineProperty(window,"devicePixelRatio",{configurable:true,value:2});
          check(first.refreshScale() && first.metrics()[7]===380,"new scale");
          if(dpr) Object.defineProperty(window,"devicePixelRatio",dpr);
          else delete window.devicePixelRatio;
          check(first.refreshScale() && first.metrics()[7]===190,"restored scale");
          check(first.metrics()[11]===1 && peer.metrics()[11]===0,"isolation");
          check(first.restoreCursor()===1 && a.style.cursor==="crosshair" &&
            a.style.getPropertyPriority("cursor")==="important","priority restore");
          first.hideCursor(true);
          a.style.cursor="move";
          first();
          check(a.style.cursor==="move" && first.restoreCursor()===-1,"external override");
          b.style.cursor="text";
          peer.hideCursor(true);
          check(peer.restoreCursor()===1 && b.style.cursor==="text","new baseline");
          const sheet=document.createElement("style");
          sheet.textContent="#peer{cursor:crosshair!important}";
          document.head.appendChild(sheet);
          check(peer.hideCursor(true)===-1 && b.style.cursor==="text","CSS refusal");
          sheet.remove();
          check(!await peer.capture(new Event("click")),"untrusted gesture");
          b.addEventListener("click",()=>b.requestPointerLock(),{once:true});
        }""")
        page.click("#peer")
        page.wait_for_function("document.pointerLockElement===document.querySelector('#peer')",timeout=5000)
        page.evaluate("""async () => {
          if(await peer.capture() || (peer.pointerState()&2)) throw Error("foreign capture");
          peer.release();
          peer();
          await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
          if(document.pointerLockElement!==document.querySelector("#peer")) throw Error("foreign release");
          document.exitPointerLock();
        }""")
        page.wait_for_function("!document.pointerLockElement")
        print("Chromium two canvases, priority, CSS refusal, external lock and detach passed")
        print("Chromium pointer lock, relative motion, resize, WASM menu release and delayed exit passed")
        browser.close()
    server.shutdown()
