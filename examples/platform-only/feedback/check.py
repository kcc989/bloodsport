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
        page.wait_for_function("!!window.run")
        page.click("canvas")
        result=page.evaluate("""() => Promise.race([run(), new Promise((_,reject)=>
            setTimeout(()=>reject(Error('pending pulse')),3000))])""")
        assert result=={"calls":7,"resets":5},result
        print("Chromium empty Gamepad snapshot, WASM pulse limits and synthetic actuator",result)
        browser.close()
    server.shutdown()
