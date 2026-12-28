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
        browser.close()
    server.shutdown()
