"""Independent integer culling, indirect records and per-pixel particle oracle."""
from struct import pack
from PIL import Image,ImageDraw

frames=[(256,160,124,0,2560),(120,96,124,0,2560),(120,96,124,1,2560),
        (120,96,124,1,0),(256,160,640,1,2560),(256,160,640,1,769)]


def reference(x,y,r,tick,n):
    image=Image.new("RGBA",(512,320),(12,23,42,255))
    draw=ImageDraw.Draw(image)
    live=0
    for i in range(n):
        seed=(i^73)+tick
        h=((seed^61)^(seed>>16))*9
        h=((h^(h>>4))*668265261)&0xffffffff
        h^=h>>15
        u=(i%64)*8+3+h%3
        v=(i//64)*8+3+(h//4)%3
        if (u-x)**2+(v-y)**2>r*r:
            continue
        live+=1
        a=2+((h>>5)&1)
        draw.rectangle((u-a,v-a,u+a-1,v+a-1),fill=(60,129,186,255) if h&1 else (247,146,115,255))
        draw.rectangle((u-1,v-1,u,v),fill=(255,237,179,255))
    return image.tobytes(),pack("<12I",(n+63)//64,1,1,6,live,0,0,6,live,0,0,0)


def verify(page,out,url):
    page.add_init_script("""{
      window.indirect=[];
      for(const [type,method] of [[GPURenderPassEncoder,"drawIndirect"],
          [GPURenderPassEncoder,"drawIndexedIndirect"],[GPUComputePassEncoder,"dispatchWorkgroupsIndirect"]]){
        const call=type.prototype[method];
        type.prototype[method]=function(buffer,offset){
          indirect.push([method,offset]);
          return call.call(this,buffer,offset);
        };
      }
    }""")
    for variant in ("","?rgba"):
        page.goto(url+"aperture.html"+variant)
        canvas=page.locator("canvas")
        for i,(x,y,r,tick,n) in enumerate(frames):
            if i==1: canvas.click(position={"x":120,"y":96})
            if i==2: page.locator("#step").click()
            if i==4: page.locator("#all").click()
            if i>=3: page.locator("#count").select_option(str(n))
            page.get_by_text(f"{x},{y} · Step {tick} · {n} · 16 resources").wait_for(timeout=15000)
            page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))")
            img,args=reference(x,y,r,tick,n)
            canvas.screenshot(path=out/f"dust-{i}.png")
            assert img==(out/f"dust-{i}.rgba").read_bytes(),("native",i)
            assert img==Image.open(out/f"dust-{i}.png").convert("RGBA").tobytes(),("web",i)
            with page.expect_download() as event:
                page.locator("#save").click()
            assert args==(out/f"dust-{i}.args").read_bytes()==event.value.path().read_bytes()
        assert page.evaluate("indirect")==[["dispatchWorkgroupsIndirect",0],["drawIndirect",0],["drawIndexedIndirect",16]]*7
        print(page.locator("output").inner_text(),"matched")
        stats=page.evaluate("""()=>{
            dispatchEvent(new PageTransitionEvent("pagehide",{persisted:false}));
            return window.stats;
        }""")
        assert stats["GPUDevice.createBuffer"]==stats["GPUBuffer.destroy"]==19,stats
        assert stats["GPUDevice.createTexture"]==stats["GPUTexture.destroy"]==1,stats
    # Deliberately use a device without BC, then trigger a real validation error.
    report=page.evaluate("""async()=>{
      const {commandDevice}=await import("./commands.js");
      const {instance}=await WebAssembly.instantiateStreaming(fetch("field.wasm"));
      const app=instance.exports;
      app.__wasm_call_ctors?.();
      const shaders=await Promise.all(["prepare","compact","halo","spark"].map(async n=>(await fetch(n+".wgsl")).text()));
      const adapter=await navigator.gpu.requestAdapter();
      const timing=adapter.features.has("timestamp-query");
      const device=await adapter.requestDevice({requiredFeatures:timing?["timestamp-query"]:[]});
      const create=s=>commandDevice(device,"rgba8unorm",app,app.tile_validate,s,true);
      const ctx=create(shaders);
      function expect(ok){if(!ok) throw Error("Aperture conformance failure");}
      const ops=app.blood_alloc(768,16),data=app.blood_alloc(10496,16);
      const plan=(phase,bc=0)=>app.dust_plan(ops,24,data,2624,phase,256,160,124,0,2560,bc);
      const texture=device.createTexture({size:[512,320],format:"rgba8unorm",usage:GPUTextureUsage.RENDER_ATTACHMENT});
      const view=texture.createView();
      expect(app.dust_seed(data,2624,73));
      expect(!ctx.capabilities.bc1 && (await ctx.submitChecked(ops,plan(0,1),data,10496,null)).stage==="preflight");
      expect(ctx.live===0);
      const setup=ctx.submitChecked(ops,plan(0),data,10496,null);
      expect((await ctx.submitChecked(ops,20,data,10496,null)).stage==="state");
      expect((await setup).ok && ctx.live===16);
      const n=plan(1);
      new Uint32Array(app.memory.buffer,ops,192)[5*8+7]=20;
      expect((await ctx.submitChecked(ops,n,data,32,view,512,320)).stage==="preflight");
      let ticks=[];
      if(timing){
        const small=device.createQuerySet({type:"timestamp",count:4});
        expect(!ctx.submit(ops,plan(1),data,32,view,512,320,small));
        small.destroy();
        const queries=device.createQuerySet({type:"timestamp",count:6});
        expect((await ctx.submitChecked(ops,plan(1),data,32,view,512,320,queries)).ok);
        const resolve=device.createBuffer({size:48,usage:GPUBufferUsage.QUERY_RESOLVE|GPUBufferUsage.COPY_SRC});
        const read=device.createBuffer({size:48,usage:GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ});
        const enc=device.createCommandEncoder();
        enc.resolveQuerySet(queries,0,6,resolve,0);
        enc.copyBufferToBuffer(resolve,0,read,0,48);
        device.queue.submit([enc.finish()]);
        await read.mapAsync(GPUMapMode.READ);
        ticks=[...new BigUint64Array(read.getMappedRange())].map(Number);
        read.unmap();
        read.destroy();resolve.destroy();queries.destroy();
        for(let i=0;i<6;i+=2) expect(ticks[i+1]>=ticks[i]);
      }
      expect(ctx.submit(ops,plan(2),data,0,null) && ctx.live===0);
      ctx.close();
      const invalid=create(["@compute @workgroup_size(1) fn wrong_entry() {}"]);
      new Uint32Array(app.memory.buffer,ops,16).set([4,1,0,0,0,0,0,0,11,0,0,0,0,0,0,0]);
      const failure=await invalid.submitChecked(ops,2,data,0,null);
      expect(failure.stage==="device" && failure.message && invalid.live===0);
      expect((await invalid.submitChecked(ops,2,data,0,null)).stage==="state");
      const broken=create([`@compute @workgroup_size(1) fn cs() {
  let bad = ;
}`]);
      const bad=await broken.submitChecked(ops,2,data,0,null);
      expect(bad.stage==="device" && bad.diagnostics.some(d=>d.resource===1 && d.shader===0 &&
        d.command===0 && d.line===2 && d.column>0 && d.type==="error") && broken.live===0);
      app.blood_free(data,10496);app.blood_free(ops,768);
      texture.destroy();
      device.destroy();
      return {timing,ticks,stage:failure.stage};
    }""")
    print(report)
