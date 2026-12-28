"""One persistent browser and one persistent Linux process per soak."""
if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
from threading import Thread
import time
from playwright.sync_api import sync_playwright

cycles=int(os.getenv("SOAK_CYCLES","256"))
if not 1<=cycles<=4096:
    raise ValueError("SOAK_CYCLES must be between 1 and 4096")
sample=Path("sample")
sample.write_bytes((bytes(range(256))*641)[:164001])
sample.chmod(0o400)
colors=[Path(name) for name in ("low","high","bad")]
for path,value in zip(colors,(b"1\n",b"9\n",b"?\n")):
    path.write_bytes(value)
    path.chmod(0o400)
start=time.monotonic()
native=subprocess.Popen(["./soak",str(cycles)])
try:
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
            page.evaluate("document.body.insertAdjacentHTML('beforeend','<input type=file multiple>')")
            page.locator("input").set_input_files([sample,*colors])
            session=page.context.new_cdp_session(page)
            def listeners():
                session.send("HeapProfiler.collectGarbage")
                return session.send("Memory.getDOMCounters")["jsEventListeners"]
            baseline=listeners()
            page.evaluate("""async()=>{
                const files=document.querySelector('input').files;
                window.soak=await (await import('./soak.js')).setup(fixture,...files);
            }""")
            stable=None
            for index in range(0,cycles,16):
                result=page.evaluate("n=>soak.batch(n)",min(cycles-index,16))
                count=listeners()
                if stable is None:
                    stable=count
                print("Chromium",result,"listeners",count,flush=True)
                assert count==stable and not errors,errors
                assert native.poll() in (None,0),"Linux probe failed"
            result=page.evaluate("soak.close()")
            final=listeners()
            print("Chromium teardown",result,"listeners",baseline,final,flush=True)
            assert final==baseline and not errors,errors
            browser.close()
        server.shutdown()
    if native.wait(timeout=60+cycles)!=0:
        raise RuntimeError(f"Linux soak exited with {native.returncode}")
    print("Both hosts passed in %.1f seconds"%(time.monotonic()-start))
finally:
    if native.poll() is None:
        native.terminate()
        native.wait()
