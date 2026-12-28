"""Compare the visible WebGPU canvas with native capture and a CPU oracle."""
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from PIL import Image
from playwright.sync_api import sync_playwright

out=Path(__file__).resolve().parents[3]/"target/field"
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
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    canvas=page.locator("canvas")
    for name,g,x,y in [("first",0,140,100),("moved",0,240,250),("rebuilt",1,240,250),("again",2,240,250)]:
        if name=="moved":
            canvas.click(position={"x":x,"y":y})
        if g:
            page.locator("#rebuild").click()
        page.get_by_text(f"Generation {g} · 8 resources · {x}, {y}",exact=True).wait_for(timeout=12000)
        page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))")
        canvas.screenshot(path=out/f"{name}.png")
        actual=Image.open(out/f"{name}.png").convert("RGBA")
        assert actual.tobytes()==(out/f"{name}.rgba").read_bytes(),name
        for px in range(0,640,7):
            for py in range(0,384,7):
                a=(px-x)**2+(py-y)**2
                b=(px-640+x)**2+(py-384+y)**2
                ring=(a//1450+b//2500)%17
                k=3 if min(a,b)<200 else 2 if ring in (0,8) else int(ring>7)
                assert actual.getpixel((px,py))==[(13,22,40,255),(43,98,148,255),(76,225,196,255),(255,236,187,255)][k]
        print(name,"matched")
    page.locator("#release").click()
    page.get_by_text("Released · 0 resources",exact=True).wait_for()
    stats=page.evaluate("stats")
    print(stats)
    assert stats=={"GPUBuffer.destroy":6,"GPUTexture.destroy":3,"GPUDevice.createBuffer":6,
                   "GPUDevice.createTexture":3,"GPUQueue.submit":4}
    assert not errors,errors
    browser.close()
server.shutdown()
