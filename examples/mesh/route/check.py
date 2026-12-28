"""Drive the visible route inspector and compare with native RGBA results."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

out = Path(__file__).resolve().parents[3] / "target/route"
server = ThreadingHTTPServer(("127.0.0.1",0), partial(SimpleHTTPRequestHandler,directory=str(out/"web")))
Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/chromium", args=[
        "--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader",
        "--use-angle=vulkan","--enable-unsafe-swiftshader"])
    page = browser.new_page(viewport={"width":960,"height":640})
    page.on("console",lambda m:print(m.text[:240]))
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.add_init_script("""{
      window.resources = {};
      for (const key of ["createBuffer","createTexture","createRenderPipelineAsync","createBindGroup"]) {
        const create=GPUDevice.prototype[key];
        GPUDevice.prototype[key]=function(...args) {
          resources[key]=(resources[key]||0)+1;
          return create.apply(this,args);
        };
      }
    }""")
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    page.get_by_text("device 1").wait_for(timeout=10000)
    print(page.locator("output").inner_text())

    def snap(name):
        page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))")
        path=out/f"{name}.png"
        page.screenshot(path=path)
        img=Image.open(path).convert("RGB")
        return img.crop((0,72,img.width,img.height-60))

    first=snap("start")
    baseline=page.evaluate("resources")
    page.mouse.move(720,320)
    moved=snap("moved")
    page.get_by_role("button").click()
    hidden=snap("hidden")
    assert baseline==page.evaluate("resources")
    page.keyboard.press("ArrowUp")
    page.set_viewport_size({"width":768,"height":512})
    page.wait_for_function("document.querySelector('canvas').width===768")
    resized=snap("resized")
    expected=baseline.copy()
    expected["createTexture"]+=1
    assert expected==page.evaluate("resources")
    print("before and after resize",baseline,expected)
    page.keyboard.press("r")
    page.get_by_text("device 2").wait_for(timeout=10000)
    restored=snap("restored")
    assert not ImageChops.difference(resized,restored).getbbox()
    for a,b in [(first,moved),(moved,hidden)]:
        assert sum(ImageChops.difference(a,b).convert("L").histogram()[20:])>500
    # Validate disposal and failed writes through a second, independent context.
    page.evaluate("""async()=>{
      const {drawList}=await import("./list.js");
      const device=await (await navigator.gpu.requestAdapter()).requestDevice();
      const list=await drawList(device,await (await fetch("./list.wgsl")).text(),"rgba8unorm",4);
      const line=list.lines(2), target=list.target();
      const paint=list.material(new Float32Array([1,0,0,1]));
      paint.update(new Float32Array([0,1,0,1]));
      function reject(fn) {
        try {fn();} catch(e) {if (e instanceof RangeError) return; throw e;}
        throw Error("invalid resource accepted");
      }
      if (target.resize(0,5)) throw Error("empty target accepted");
      reject(()=>list.mesh(new Float32Array(6),new Uint32Array([0,1,2])));
      reject(()=>line.update(new Float32Array(3)));
      reject(()=>line.update(new Float32Array(12)));
      line.update(new Float32Array(6));
      line.close(); line.close();
      reject(()=>line.update(new Float32Array(6)));
      paint.close();
      reject(()=>paint.update(new Float32Array(4)));
      list.close(); list.close(); device.destroy();
    }""")
    assert not errors,errors
    browser.close()
server.shutdown()

for name,page_image in zip(["start","moved","hidden","resized","restored"],
                           [first,moved,hidden,resized,restored]):
    w,h=page_image.width,page_image.height+132
    frame=Image.frombytes("RGBA",(w,h),(out/f"{name}.rgba").read_bytes()).convert("RGB")
    frame.save(out/f"native-{name}.png")
    err=ImageChops.difference(page_image,frame.crop((0,72,w,h-60)))
    peak=max(high for _,high in err.getextrema())
    print(name,peak)
    assert peak<=1
