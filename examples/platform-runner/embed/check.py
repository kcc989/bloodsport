from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from threading import Thread
from playwright.sync_api import sync_playwright

with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory="public")) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"),
            args=["--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader",
                  "--use-angle=swiftshader","--enable-unsafe-swiftshader"])
        page=browser.new_page()
        errors=[]
        page.on("pageerror",lambda error: errors.append(str(error)))
        page.goto(f"http://127.0.0.1:{server.server_port}/?test")
        page.wait_for_function("!!window.fixture")
        session=page.context.new_cdp_session(page)
        def counts():
            session.send("HeapProfiler.collectGarbage")
            return session.send("Memory.getDOMCounters")["jsEventListeners"]
        before=counts()
        print(page.evaluate("async () => (await import('./probe.js')).probe(fixture)"))
        after=counts()
        print("Chromium page listener counts before and after",before,after)
        assert before==after
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        def expect(text):
            page.wait_for_function("s=>document.querySelector('output').value===s",arg=text,timeout=5000)
        expect("0 / 0")
        page.locator("canvas").first.click()
        page.keyboard.press("k")
        expect("1 / 0")
        page.locator("button").first.click()
        expect("off / 0")
        page.locator("canvas").last.click()
        page.keyboard.press("j")
        expect("off / 1")
        page.locator("button").first.click()
        expect("0 / 1")
        page.goto(f"http://127.0.0.1:{server.server_port}/?test")
        page.wait_for_function("!!window.fixture")
        before=counts()
        print(page.evaluate("async () => (await import('./gpu-probe.js')).probe(fixture)"))
        after=counts()
        print("WebGPU page listeners",before,after)
        assert before==after
        page.goto(f"http://127.0.0.1:{server.server_port}/?gpu")
        expect("0 / 0")
        page.locator("canvas").first.click()
        page.keyboard.press("k")
        expect("1 / 0")
        page.evaluate('document.querySelector("canvas").getContext("webgpu").getConfiguration().device.destroy()')
        expect("lost / 0")
        page.get_by_text("Retry K").click()
        expect("1 / 0")
        assert not errors,errors
        browser.close()
    server.shutdown()
