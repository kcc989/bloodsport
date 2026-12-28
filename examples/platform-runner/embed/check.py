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
        page.goto(f"http://127.0.0.1:{server.server_port}/cooperate.html?test")
        page.wait_for_function("!!window.views")
        sections=page.locator("section")
        def start(i):
            sections.nth(i).get_by_text("Resume with audio").click()
            page.wait_for_function("i=>views[i].state().stream && views[i].state().frames>0",arg=i,timeout=5000)
        start(0)
        start(1)
        sections.first.locator("canvas").click()
        page.keyboard.down("k")
        assert page.evaluate("views[0].state().held")
        page.evaluate("views[0].pause()")
        page.keyboard.up("k")
        page.keyboard.press("k")
        assert page.evaluate("views[0].state().presses===1")
        page.wait_for_function("views[0].state().audio==='suspended'")
        assert page.evaluate("!views[0].state().held && !views[0].state().queued && !views[0].state().stream")
        peer=page.evaluate("views[1].state().frames")
        page.wait_for_function("n=>views[1].state().frames>n && views[1].state().audio==='running'",arg=peer)
        start(0)
        page.evaluate("""()=>{
          Object.defineProperty(document,'hidden',{value:true,configurable:true});
          document.dispatchEvent(new Event('visibilitychange'));
          delete document.hidden;
          document.dispatchEvent(new Event('visibilitychange'));
        }""")
        page.wait_for_function("views.every(v=>v.state().audio==='suspended' && !v.state().queued && !v.state().stream)",polling=100,timeout=5000)
        start(0)
        page.evaluate("document.dispatchEvent(new Event('freeze')); document.dispatchEvent(new Event('resume'))")
        page.wait_for_function("views[0].state().audio==='suspended'")
        assert page.evaluate("views.every(v=>v.state().status==='paused')")
        before=counts()
        for _ in range(8):
            start(0)
            page.evaluate("views[0].pause()")
            page.wait_for_function("views[0].state().audio==='suspended'")
        after=counts()
        print("Cooperative listeners",before,after)
        assert before==after
        page.evaluate("Promise.all(views.map(v=>v.close()))")
        print(page.evaluate("""async ()=>{
          const {cooperate}=await import('./cooperate.js');
          const api=(await WebAssembly.instantiateStreaming(fetch('./pulse.wasm'))).instance.exports;
          let release,ready,closed=0;
          const barrier=new Promise(resolve=>ready=resolve);
          const v=cooperate(api,document.querySelector('canvas'),'K4',()=>{},async ()=>{
            ready();
            await new Promise(resolve=>release=resolve);
            return {close(){closed++}};
          });
          const p=v.resume(true);
          await barrier;
          v.pause();
          if(await v.resume()) throw Error('unbounded startup');
          release();
          if(await p || closed!==1 || v.state().queued) throw Error('late stream');
          const raf=window.requestAnimationFrame;
          let stale;
          window.requestAnimationFrame=cb=>{stale=cb;return raf(cb)};
          await v.resume();
          window.requestAnimationFrame=raf;
          v.pause();
          await v.resume();
          stale();
          if(v.state().frames!==0 || !v.state().queued) throw Error('stale frame');
          await v.close();
          return 'late audio and frame rejected';
        }"""))
        assert not errors,errors
        browser.close()
    server.shutdown()
