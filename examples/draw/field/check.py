"""Compare the visible WebGPU canvas with native capture and a CPU oracle."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from PIL import Image
from playwright.sync_api import sync_playwright

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--helios",action="store_true",help="Only compare Helios after native.sh --helios")
args=parser.parse_args()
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
    if args.helios:
        import helios_test
        helios_test.verify(page,out,f"http://127.0.0.1:{server.server_port}/")
        assert not errors,errors
        browser.close()
        server.shutdown()
        raise SystemExit(0)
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
    page.goto(f"http://127.0.0.1:{server.server_port}/tiles.html")
    for name,depth,shift in [("depth","on",0),("flat","off",0),("shift","on",11)]:
        if name!="depth":
            page.locator("#depth").click()
        if shift:
            canvas.click(position={"x":shift,"y":100})
        page.get_by_text(f"Depth {depth} · Shift {shift} · 14 resources",exact=True).wait_for(timeout=12000)
        page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))")
        canvas.screenshot(path=out/f"{name}.png")
        actual=Image.open(out/f"{name}.png").convert("RGBA")
        assert actual.tobytes()==(out/f"{name}.rgba").read_bytes(),name
        print(name,"matched")
    with page.expect_download() as download:
        page.locator("#save").click()
    raw=download.value.path().read_bytes()
    assert len(raw)==127*64*4 and raw==(out/"tiles.rgba").read_bytes()
    for y in range(64):
        for x in range(127):
            i=(y*127+x)*4
            grid=((x+11)//16+y//16)%2
            rgb=(60,196,178) if (x+11+y)%16<3 else (36,78,114) if grid else (13,22,40)
            assert raw[i:i+4]==bytes((*rgb,255))
    from PIL import ImageChops
    difference=ImageChops.difference(Image.open(out/"depth.png").convert("RGB"),
                                     Image.open(out/"flat.png").convert("RGB"))
    assert difference.getbbox()==(160,96,480,288)
    assert difference.convert("L").histogram()[0]==640*384-320*192
    page.evaluate("""async ()=>{
      const {commandDevice}=await import("./commands.js");
      const {instance}=await WebAssembly.instantiateStreaming(fetch("field.wasm"));
      const app=instance.exports;
      app.__wasm_call_ctors?.();
      const device=await (await navigator.gpu.requestAdapter()).requestDevice();
      device.pushErrorScope("validation");
      const shaders=await Promise.all(["tiles","surface"].map(async s=>(await fetch(s+".wgsl")).text()));
      const ctx=commandDevice(device,"rgba8unorm",app,app.tile_validate,shaders,true);
      const target=device.createTexture({size:[640,384],format:"rgba8unorm",usage:GPUTextureUsage.RENDER_ATTACHMENT});
      const view=target.createView(),op=app.blood_alloc(544,16),data=app.blood_alloc(224,16);
      const expect=ok=>{if(!ok) throw Error("Indexed conformance failure");};
      const plan=phase=>app.tile_plan(op,17,data,56,phase,1,0);
      const submit=(count,width=640)=>ctx.submit(op,count,data,224,view,width,384);
      const unavailable=async limit=>{
        try {await ctx.read(3,limit);} catch {return;}
        throw Error("Readback should be rejected");
      };
      expect(submit(plan(0)) && ctx.live===14);
      await unavailable(32768);
      expect(plan(1)===4 && !submit(4,639));
      expect(!ctx.submit(op+64,2,data,224,view,640,384));
      const words=new Uint32Array(app.memory.buffer,op,136);
      words.set([7,2,0,160,48,0,0,0]);
      new Uint32Array(app.memory.buffer,data,56)[40]=8;
      expect(!submit(4));
      await unavailable(32768);
      expect(submit(plan(1)));
      await unavailable(32767);
      const reading=ctx.read(3,32768);
      await unavailable(32768);
      expect(submit(plan(2)) && ctx.live===0);
      expect((await reading).rgba.length===32512);
      await unavailable(32768);
      ctx.close();
      expect(!submit(4));
      expect(!(await device.popErrorScope()));
      app.blood_free(op,544);
      app.blood_free(data,224);
      target.destroy();
      device.destroy();
    }""")
    from graph_test import verify
    verify(page,out,f"http://127.0.0.1:{server.server_port}/")
    import press_test
    press_test.verify(page,out,f"http://127.0.0.1:{server.server_port}/")
    import canopy_test
    canopy_test.verify(page,out,f"http://127.0.0.1:{server.server_port}/")
    import aperture_test
    aperture_test.verify(page,out,f"http://127.0.0.1:{server.server_port}/")
    import silk_test
    silk_test.verify(page,out,f"http://127.0.0.1:{server.server_port}/")
    import orbit_test
    orbit_test.verify(page,out,f"http://127.0.0.1:{server.server_port}/")
    import glow_test
    glow_test.verify(page,out,f"http://127.0.0.1:{server.server_port}/")
    import ink_test
    ink_test.verify(page,out,f"http://127.0.0.1:{server.server_port}/")
    import pond_test
    pond_test.verify(page,out,f"http://127.0.0.1:{server.server_port}/")
    import span_test
    span_test.verify(page,out,f"http://127.0.0.1:{server.server_port}/")
    import transit_test
    transit_test.verify(page,out,f"http://127.0.0.1:{server.server_port}/")
    import vesper_test
    vesper_test.verify(page,out,f"http://127.0.0.1:{server.server_port}/")
    import order_test
    order_test.verify(page,out,f"http://127.0.0.1:{server.server_port}/")
    import helios_test
    helios_test.verify(page,out,f"http://127.0.0.1:{server.server_port}/")
    assert not errors,errors
    browser.close()
server.shutdown()
