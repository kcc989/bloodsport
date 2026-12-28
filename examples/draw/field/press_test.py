"""Compare all four frames and every storage and uniform byte on SwiftShader."""
from struct import pack
from PIL import Image


def verify(page,out,url):
    page.add_init_script("""{
      window.transfers=[];
      for(const [obj,name] of [[GPUCommandEncoder,"copyTextureToTexture"],[GPUCommandEncoder,"clearBuffer"],[GPUCommandEncoder,"copyBufferToBuffer"],
          [GPURenderPassEncoder,"drawIndexed"],[GPURenderPassEncoder,"setStencilReference"]]){
        const original=obj.prototype[name];
        obj.prototype[name]=function(...args){
          transfers.push([name,...args.filter(x=>typeof x==="number")]);
          return original.apply(this,args);
        };
      }
    }""")
    page.goto(url+"press.html")
    def download(label):
        with page.expect_download() as event:
            page.get_by_role("button",name=label,exact=True).click()
        return event.value.path().read_bytes()
    for i,name in enumerate(("coral","mint","iris","inverted")):
        level=i%3
        if i:
            page.locator("#mip").click()
        if i==3:
            page.locator("#stencil").click()
        page.get_by_text(f"Mip {level} · "+("Outside" if i==3 else "Inside"),exact=True).wait_for(timeout=12000)
        page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))")
        page.locator("canvas").screenshot(path=out/f"{name}.png")
        image=Image.open(out/f"{name}.png").convert("RGBA")
        assert image.tobytes()==(out/f"{name}.rgba").read_bytes()==download("Image"),name
        if not i:
            events=page.evaluate("transfers")
            assert sum(e[0]=="copyTextureToTexture" for e in events)==1
            assert [e[1:3] for e in events if e[0]=="drawIndexed"]==[[6,3],[6,3]]
            assert [e[1] for e in events if e[0]=="setStencilReference"]==[1,1]
            assert [e[1:] for e in events if e[0]=="clearBuffer"]==[[0,1024],[48,16]]
            assert [e[1:] for e in events if e[0]=="copyBufferToBuffer"]==[[j*16,j*256,16] for j in range(4)]
        ink=[(239,119,75,255),(37,207,174,255),(146,157,245,255)][level]
        overlay=(255,216,0,255)
        for x in (96,256,416):
            assert image.getpixel((x,210))==ink
            assert image.getpixel((x,160))==(ink if i==3 else overlay)
            assert image.getpixel((x,45))==(overlay if i==3 else (12,23,42,255))
        assert len(image.getcolors())>3
        rows=[bytes(ink)+bytes(12),bytes(overlay)+bytes(12),pack("<4I",72,108,0,8),pack("<4I",68,80,44,2)]
        assert download("Storage")==b"".join(rows[:3])+bytes(16)
        assert download("Uniforms")==b"".join(row+bytes(240) for row in rows)
        print(name,"matched")
    page.evaluate("""async ()=>{
      const {commandDevice}=await import("./commands.js");
      const {instance}=await WebAssembly.instantiateStreaming(fetch("field.wasm"));
      const app=instance.exports;
      app.__wasm_call_ctors?.();
      const device=await (await navigator.gpu.requestAdapter()).requestDevice();
      device.pushErrorScope("validation");
      const shaders=await Promise.all(["press","stamp","copy"].map(async s=>(await fetch(s+".wgsl")).text()));
      const ctx=commandDevice(device,"rgba8unorm",app,app.tile_validate,shaders,true);
      const target=device.createTexture({size:[512,320],format:"rgba8unorm",usage:GPUTextureUsage.RENDER_ATTACHMENT});
      const view=target.createView(),op=app.blood_alloc(896,16),data=app.blood_alloc(320,16);
      const expect=ok=>{if (!ok) throw Error("Transfer conformance failure");};
      const plan=phase=>app.press_plan(op,28,data,80,phase,0,1);
      const submit=count=>ctx.submit(op,count,data,320,view,512,320);
      const reject=async fn=>{
        try {await fn();} catch {return;}
        throw Error("Unexpected readback success");
      };
      const setup=plan(0);
      // A three-layer 2D array cannot be bound as a cube.
      new Uint32Array(app.memory.buffer,op,224)[11*8+7]^=(5^6)<<5;
      expect(!submit(setup) && !ctx.live);
      expect(submit(plan(0)) && ctx.live===19);
      const n=plan(1);
      const words=new Uint32Array(app.memory.buffer,op,224);
      words[13*8+2]=1024;
      expect(!submit(n));
      await reject(()=>ctx.read(19,512*320*4));
      expect(submit(plan(1)));
      await reject(()=>ctx.readBuffer(3,0,64,63));
      await reject(()=>ctx.readBuffer(3,2,4,4));
      await reject(()=>ctx.readBuffer(3,60,8,8));
      await reject(()=>ctx.readBuffer(10,0,4,4));
      const pending=ctx.readBuffer(4,768,16,16);
      await reject(()=>ctx.readBuffer(3,0,64,64));
      expect(submit(plan(2)) && ctx.live===0);
      expect([...new Uint32Array((await pending).buffer)].join()==="68,80,44,2");
      await reject(()=>ctx.readBuffer(3,0,64,64));
      ctx.close();
      expect(!(await device.popErrorScope()));
      app.blood_free(op,896);
      app.blood_free(data,320);
      target.destroy();
      device.destroy();
    }""")
