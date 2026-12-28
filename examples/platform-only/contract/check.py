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
        errors=[]
        page.on("pageerror",lambda error: errors.append(str(error)))
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        assert not errors,errors
        page.wait_for_function("!!window.contract",timeout=5000)
        for key in ("1","0","Enter","Backspace","ShiftLeft","ControlRight","F1","Home","q"):
            page.keyboard.press(key)
        trace=page.evaluate("contract.trace")
        assert trace==[[code,bits] for code in (30,39,40,42,225,228,58,74,20) for bits in (3,4)],trace
        page.evaluate("contract.close()")
        assert not errors,errors
        print("Chromium/WASM contract passed",trace)
        page.evaluate("async()=>{window.probe=(await import('./events.js')).setup()}")
        page.keyboard.insert_text("aé")
        page.evaluate("probe.finishText()")
        box=page.locator("canvas").bounding_box()
        page.mouse.move(box["x"]+32,box["y"]+24)
        for button in ("left","right"):
            page.mouse.down(button=button)
        for button in ("left","right"):
            page.mouse.up(button=button)
        page.mouse.wheel(0,16)
        page.wait_for_function("probe.events.some(e=>e.kind===24 && e.b===4096)",timeout=4000)
        page.evaluate("probe.finish()")
        assert not errors,errors
        print("Chromium text, wheel, chord and controller passed")
        downloads=[]
        page.on("download",lambda download: downloads.append(download))
        page.evaluate("async()=>await (await import('./grants.js')).grants()")
        for action,status in [("staleRead",-4),("frozen",-4),("select",3),("replace",-8),
                              ("revoked",-5),("beforeClose",-8),("afterClose",-4),("success",3)]:
            page.evaluate("name=>{window.action=name;window.result=null}",action)
            page.get_by_text("Grant",exact=True).click()
            assert page.evaluate("window.result")==status,action
        assert not downloads and not errors,errors
        print("Gesture refusal, drop, cancellation and commit outcomes passed")
        browser.close()
    server.shutdown()
