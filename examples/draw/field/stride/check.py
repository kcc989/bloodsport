"""Compare the visible WebGPU canvas with native capture and a CPU oracle."""
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from PIL import Image
import base64
import numpy as np
from statistics import median
from playwright.sync_api import sync_playwright

out=Path(__file__).resolve().parents[4]/"target/stride"
server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(out/"web")))
Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path="/usr/bin/chromium",args=[
        "--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader",
        "--use-angle=vulkan","--enable-unsafe-swiftshader"])
    page=browser.new_page(viewport={"width":800,"height":540})
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("console",lambda m:print(m.text[:400]))
    page.add_init_script("""{
      window.stats={};
      for(const [obj,name] of [[GPUBuffer,"destroy"],[GPUTexture,"destroy"],
          [GPUDevice,"createBuffer"],[GPUDevice,"createTexture"],[GPUQueue,"submit"]]){
        const fn=obj.prototype[name],key=obj.name+"."+name;
        obj.prototype[name]=function(...args){
          stats[key]=(stats[key]||0)+1;
          return fn.apply(this,args);
        };
      }
    }""")
    def run(gpu):
        name="palette" if gpu else "stride"
        page.goto(f"http://127.0.0.1:{server.server_port}/?measure"+("&gpu" if gpu else ""))
        page.wait_for_function("!!window.timings",timeout=60000)
        print(name,"browser ms",list(map(median,page.evaluate("timings"))))
        def compare(mode,frame,generation=1):
            page.get_by_text(f"Device {generation} · Frame {frame} · {32 if gpu else 27} resources",exact=True).wait_for(timeout=8000)
            page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))")
            file=out/f"{name}-web-{mode}-{frame}-{generation}.png"
            page.locator("canvas").screenshot(path=file)
            web=np.array(Image.open(file).convert("RGB"),dtype=int)
            native=np.fromfile(out/f"{name}-{mode}-{frame}.rgba",np.uint8).reshape(384,640,4)[:,:,:3]
            delta=np.abs(web-native)
            print("compare",mode,frame,generation,delta.max(),delta.mean())
            assert delta.max()<=1 and delta.mean()<.01
            if gpu and mode==1 and generation==1:
                data=base64.b64decode(page.evaluate("pairBytes()"))
                pairs=np.frombuffer(data,"<f4")
                cpu=np.fromfile(out/f"pose-{frame}.bin","<f4")
                print("browser vertices",frame,abs(pairs-cpu).max())
                assert pairs.shape==(22296,) and abs(pairs-cpu).max()<2e-6
        for mode in (1,3,5,0,2,4):
            if mode!=1: page.locator("select").select_option(str(mode))
            for frame in range(16):
                if frame: page.locator("#step").click()
                if mode in (1,3,5) or frame in (7,15): compare(mode,frame)
        page.locator("select").select_option("1")
        for _ in range(7): page.locator("#step").click()
        page.locator("#device").click()
        compare(0,7,2)
        page.locator("#restart").click()
        for _ in range(7): page.locator("#step").click()
        compare(1,7,2)
        stats=page.evaluate("""()=>{
            dispatchEvent(new PageTransitionEvent("pagehide",{persisted:false}));
            return window.stats;
        }""")
        assert stats["GPUDevice.createTexture"]==stats["GPUTexture.destroy"]==10,stats
        assert stats["GPUDevice.createBuffer"]==stats["GPUBuffer.destroy"]==(32 if gpu else 10),stats
        assert not errors,errors
    run(False)
    run(True)
    browser.close()
server.shutdown()
