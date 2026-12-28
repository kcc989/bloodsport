"""Opt-in, localhost-only SwiftShader proof. Run after build.sh."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import json
import sys

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

out = Path(__file__).resolve().parents[2] / "target/rig-view"
shell = "--shell" in sys.argv
cpu = "--cpu" in sys.argv
shadow = 512 if "--low" in sys.argv else 1024
mesh = "preview" if "--preview" in sys.argv else "shell" if shell else "robot"
if "--knight" in sys.argv:
    mesh = "knight-low" if "--lod" in sys.argv else "knight"
if "--morph" in sys.argv:
    mesh = "morph"
if "--frames" in sys.argv:
    mesh = "frames"
if "--paint" in sys.argv:
    mesh="paint"
if "--studio" in sys.argv:
    mesh = "studio"
if "--cooked" in sys.argv:
    mesh = "cooked"
skin = "cpu" if cpu else "gpu"
handler = partial(SimpleHTTPRequestHandler, directory=str(out / "web"))
out = out / f"{mesh}-{skin}-{shadow}"
out.mkdir(exist_ok=True)
server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
Thread(target=server.serve_forever, daemon=True).start()

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=[
        "--enable-unsafe-webgpu", "--enable-features=Vulkan",
        "--use-vulkan=swiftshader", "--use-angle=vulkan", "--enable-unsafe-swiftshader",
    ])
    page = browser.new_page(viewport={"width": 960, "height": 540})
    if mesh == "cooked":
        page.route("**/*.glb",lambda route:route.abort())
        page.route("**/*.rgba",lambda route:route.abort())
    if mesh=="paint":
        page.add_init_script("""{
          window.airTrace=[];
          const write=GPUQueue.prototype.writeBuffer, submit=GPUQueue.prototype.submit;
          let start=0,packet=0;
          GPUQueue.prototype.writeBuffer=function(...args){
            if ([448,592,640,784,976,1360].includes(args[2].byteLength)) {
              start=performance.now();
              packet=args[2].byteLength;
            }
            return write.apply(this,args);
          };
          GPUQueue.prototype.submit=function(...args){
            const result=submit.apply(this,args);
            if (packet) {
              const size=packet,before=start;
              packet=0;
              this.onSubmittedWorkDone().then(()=>airTrace.push([size,performance.now()-before]));
            }
            return result;
          };
          window.stats={devices:0,closed:0,buffers:0,textures:0};
          for(const [type,method,key,step] of [
            [GPUAdapter,"requestDevice","devices",1],[GPUDevice,"destroy","closed",1],
            [GPUDevice,"createBuffer","buffers",1],[GPUBuffer,"destroy","buffers",-1],
            [GPUDevice,"createTexture","textures",1],[GPUTexture,"destroy","textures",-1]]) {
            const original=type.prototype[method];
            type.prototype[method]=function(...args){
              const result=original.apply(this,args);
              stats[key]+=step;
              return result;
            };
          }
        }""")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda msg: print(msg.text[:280]))
    if "--bench" in sys.argv:
        # Observe the actual application's queue. Sampling does not wait inside
        # the render loop and may include GPU backlog and JS event dispatch.
        page.add_init_script("""{
          const submit = GPUQueue.prototype.submit;
          const raf = window.requestAnimationFrame.bind(window);
          let start;
          window.requestAnimationFrame = fn => raf(t => {start = performance.now(); fn(t)});
          GPUQueue.prototype.submit = function(commands) {
            const began = start;
            const samples = window.samples;
            const result = submit.call(this, commands);
            if (samples && samples.length < 51) {
              const row = [began, performance.now() - began, null];
              samples.push(row);
              this.onSubmittedWorkDone().then(() => row[2] = performance.now() - began);
            }
            return result;
          };
        }""")
    query = "mesh=shell&lod=1" if mesh == "preview" else f"mesh={mesh}"
    if "--variant" in sys.argv:
        query += "&bgra&overlay&blend=add&cull=back"
    page.goto(f"http://127.0.0.1:{server.server_port}/?{query}&skin={skin}&shadow={shadow}&probe")
    page.wait_for_function("!document.querySelector('footer').innerText.includes('Loading')")
    print(browser.version, page.locator("footer").inner_text())
    assert f"{skin.upper()} skin" in page.locator("footer").inner_text()
    page.mouse.click(480, 270)
    for name, x in [("rest", 1), ("right", 240), ("left", 720), ("flat", 720)]:
        if name == "flat":
            page.keyboard.press("s")
        page.mouse.move(x, 300)
        page.wait_for_timeout(450)
        page.screenshot(path=out / f"{name}.png")
        if mesh in ("morph","frames","paint") and "--compare" in sys.argv and name!="flat":
            import numpy as np
            with page.expect_download() as event:
                page.keyboard.press("v")
            raw=np.fromfile(event.value.path(),"<f4")
            ref=np.fromfile(out/f"reference-{x//8}.bin","<f4")
            n=3716
            xyz=raw[:n*4].reshape(-1,4)[:,:3]
            expected=ref[:n*3].reshape(-1,3)
            if mesh in ("frames","paint"):
                frame=raw[4*n:].reshape(n,8)
                cpu=ref[3*n:].reshape(n,7)
                normal,tangent=frame[:,:3],frame[:,4:7]
                peaks=[np.abs(normal-cpu[:,:3]).max(),np.abs(tangent-cpu[:,3:6]).max()]
                assert all(v<1e-5 for v in peaks)
                assert np.array_equal(frame[:,7],cpu[:,6]) and set(frame[:,7])=={-1,1}
                assert np.abs(np.sum(normal*tangent,axis=1)).max()<1e-5
                print("normal and tangent errors",peaks)
            peak=np.abs(xyz-expected).max()
            assert xyz.shape==(3716,3) and peak<1e-5,peak
            print("WebGPU vs Blood CPU",name,peak)
    page.keyboard.press("s")
    if mesh in ("studio","cooked"):
        for key in "dpt":
            page.keyboard.press(key)
            page.wait_for_timeout(450)
            page.screenshot(path=out / f"without-{key}.png")
            page.keyboard.press(key)
    if mesh=="paint":
        for key in "nmgebq":
            page.keyboard.press(key)
            page.wait_for_timeout(550)
            page.screenshot(path=out/f"override-{key}.png")
            page.keyboard.press(key)
        page.wait_for_timeout(500)
        page.screenshot(path=out/"restored.png")
        def toggle(key,size):
            page.evaluate("airTrace.length=0")
            page.keyboard.press(key)
            page.wait_for_function("size=>airTrace.some(t=>t[0]===size)",arg=size)
            page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())))")
            return page.evaluate("size=>airTrace.find(t=>t[0]===size)[1]",size)
        plain="header,footer,nav{visibility:hidden}"
        def capture_air(label,count,step):
            page.screenshot(path=out/f"{label}.png",style=plain)
            if "--compare" in sys.argv:
                native=Image.frombytes("RGBA",(960,540),(out/f"rig-{count}-{step}.rgba").read_bytes())
                native.save(out/f"native-{label}.png")
                expected=native.convert("RGB")
                actual=Image.open(out/f"{label}.png").convert("RGB")
                difference=ImageChops.difference(expected,actual)
                assert max(hi for _,hi in difference.getextrema())<=1,(label,difference.getextrema())
        toggle("f",592)
        page.screenshot(path=out/"mist-ui.png")
        capture_air("mist",1,10)
        toggle("q",592)
        capture_air("column",1,13)
        toggle("q",592)
        toggle("h",592)
        capture_air("haze",1,11)
        toggle("q",592)
        capture_air("scatter",1,12)
        toggle("q",592)
        toggle("h",448)
        # Cycle the active prefix at one fixed pose. The first pass warms
        # the pipeline and records the visible compositor images.
        from lamp_reference import verify_lamps
        lamps=[0,1,4,8,16]
        work={n:[] for n in lamps}
        for sample in range(6):
            for i,n in enumerate(lamps):
                elapsed=toggle("l",592+48*n)
                if sample:
                    work[n].append(elapsed)
                else:
                    capture_air("lamps-"+str(n),1,14+i)
                    if n==4:
                        toggle("f",784)
                        capture_air("lamps-mist",1,19)
                        toggle("f",784)
                    if n==16:
                        page.screenshot(path=out/"lamps-ui.png")
            toggle("l",448)
        verify_lamps({n:Image.open(out/f"lamps-{n}.png").convert("RGB") for n in (0,1,4)})
        (out/"lamps-web.json").write_text(json.dumps(work))
        # Compare alternating updates at the identical paused pose.
        timings=[]
        for i in range(9):
            pair=[toggle("f",592),toggle("f",448)]
            if i: timings.append(pair)
        (out/"fog-web.json").write_text(json.dumps(timings))
    for n in (1, 10, 50):
        page.get_by_role("button", name=str(n), exact=True).click()
        page.wait_for_timeout(550)
        page.screenshot(path=out / f"{n}.png")
        if mesh=="paint" and n>1:
            toggle("f",592)
            capture_air("mist-"+str(n),n,4)
            toggle("f",448)
    print(page.locator("footer").inner_text())
    def image(name):
        return Image.open(out / f"{name}.png").convert("RGB").crop((0, 80, 960, 475))

    for a, b in [("left", "right"), ("left", "flat"), ("1", "10"), ("10", "50")]:
        hist = ImageChops.difference(image(a), image(b)).convert("L").histogram()
        assert sum(hist[16:]) > 2000, (a, b)
    if mesh in ("studio","cooked"):
        for key in "dpt":
            delta = ImageChops.difference(image("left"), image(f"without-{key}"))
            assert sum(delta.convert("L").histogram()[16:]) > 500, key
    if mesh=="paint":
        assert image("restored").tobytes()==image("left").tobytes()
        # Isolate the saturated opacity branch on a known emission texel.
        def scattered(v,light):
            linear=((v/255+0.055)/1.055)**2.4
            x=0.6*linear+0.4*light
            return round(255*(1.055*(x/(1+x))**(1/2.4)-0.055))
        rgb=tuple(map(scattered,(128,64,32),(0.32,0.115,0.035)))
        colors=image("scatter").crop((424,30,524,195)).getcolors(16500)
        verified=sum(n for n,c in colors if max(abs(x-y) for x,y in zip(c,rgb))<=1)
        print("fog radiance",rgb,verified)
        assert verified>14000
        # Independent midpoint integration along rays to the unlit floor.
        # The camera basis and y=0 floor are from main.blood, one actor.
        import math
        column=Image.open(out/"column.png").convert("RGB")
        norm=math.hypot(1.35,4.5)
        peak=0
        for py in range(240,470,10):
            b=(270-py-.5)/(270*2.45)
            for px in (180,760):
                a=(px+.5-480)/(270*2.45)
                distance=2.5*math.sqrt(1+a*a+b*b)*norm/(1.35-4.5*b)
                ds=(distance-1.2)/1024
                tau=sum(.48*math.exp(-1.3*(2.5*(1-(1.2+(k+.5)*ds)/distance)-.1))*ds
                        for k in range(1024))
                expected=[]
                for v in (.028,.085,.19):
                    x=v*(1-math.exp(-tau))
                    expected.append(round(255*(1.055*(x/(1+x))**(1/2.4)-.055)))
                peak=max(peak,max(abs(v-e) for v,e in zip(column.getpixel((px,py)),expected)))
        print("fog column peak",peak)
        assert peak<=1
        assert image("mist").tobytes()!=image("haze").tobytes()
        for k,key in enumerate("nmgebq"):
            sample=image(f"override-{key}")
            delta=ImageChops.difference(sample,image("left"))
            print(key,"changed",sum(delta.convert("L").histogram()[4:]))
            assert sum(delta.convert("L").histogram()[4:])>500
            if key in "geb":
                assert delta.getbbox()[3]<250 and sum(delta.convert("L").histogram()[4:])>5000
            if key=="q":
                # Fully lit by a single known emission texel. Decode, tone-map and encode.
                def reference(v):
                    linear=((v/255+0.055)/1.055)**2.4
                    return round(255*(1.055*(linear/(1+linear))**(1/2.4)-0.055))
                rgb=tuple(map(reference,(128,64,32)))
                pixels=sample.crop((424,30,524,195)).getcolors(16500)
                assert sum(n for n,c in pixels if max(abs(x-y) for x,y in zip(c,rgb))<=1)>14000,rgb
            if key=="m":
                assert delta.getbbox()[3]<250 and sum(delta.convert("L").histogram()[4:])>20000
            if "--compare" in sys.argv:
                native=Image.frombytes("RGBA",(960,540),(out/f"rig-1-{4+k}.rgba").read_bytes())
                diff=ImageChops.difference(sample,native.convert("RGB").crop((0,80,960,475)))
                assert max(hi for _,hi in diff.getextrema())<=1
    if "--compare" in sys.argv:
        for i, name in enumerate(["rest", "right", "left", "flat", "10", "50"]):
            count = name if i >= 4 else "1"
            step = 2 if i >= 4 else i
            data = (out / f"rig-{count}-{step}.rgba").read_bytes()
            native = Image.frombytes("RGBA", (960, 540), data).convert("RGB")
            native.save(out / f"native-{name}.png")
            delta = ImageChops.difference(image(name), native.crop((0, 80, 960, 475)))
            assert max(hi for _, hi in delta.getextrema()) <= 1, name
        print("Six native/browser scene comparisons within 1 RGB level")
    for _ in range(12):
        page.keyboard.press("ArrowRight")
    page.wait_for_timeout(650)
    page.screenshot(path=out / "culled.png")
    assert sum(ImageChops.difference(image("50"),image("culled")).convert("L").histogram()[16:]) > 5000
    page.keyboard.press("Home")
    page.mouse.click(480, 270)
    if "--bench" in sys.argv:
        result = {}
        for n in (1, 10, 50):
            page.get_by_role("button", name=str(n), exact=True).click()
            page.evaluate("window.samples = []")
            page.wait_for_function("samples.length === 51 && samples.every(s => s[2] !== null)", timeout=240000)
            rows = page.evaluate("window.samples")
            print("measured", mesh, skin, n, flush=True)
            result[n] = [[row[0]-rows[i-1][0], *row[1:]] for i, row in enumerate(rows) if i >= 11]
        (out / "web.json").write_text(json.dumps(result))
    assert "Move to orbit" in page.locator("footer").inner_text()
    if mesh=="paint":
        page.mouse.click(480,270)
        page.mouse.move(720,300)
        toggle("f",592)
        for n in (0,1,4): toggle("l",592+48*n)
        old=page.evaluate("stats")
        page.set_viewport_size({"width":640,"height":400})
        page.wait_for_function("document.querySelector('canvas').width===640")
        page.set_viewport_size({"width":960,"height":540})
        page.wait_for_function("document.querySelector('canvas').width===960")
        page.keyboard.press("r")
        page.wait_for_function("stats.devices===2 && stats.closed===1 && document.querySelector('footer').innerText.includes('Move to orbit')")
        page.mouse.click(480,270)
        page.mouse.move(720,300)
        page.wait_for_timeout(550)
        page.screenshot(path=out/"rebuilt.png")
        assert image("rebuilt").tobytes()==image("left").tobytes()
        toggle("f",592)
        page.screenshot(path=out/"mist-rebuilt.png",style=plain)
        assert image("mist-rebuilt").tobytes()==image("mist").tobytes()
        for n in (0,1,4): toggle("l",592+48*n)
        page.screenshot(path=out/"lamps-rebuilt.png",style=plain)
        assert image("lamps-mist").tobytes()==image("lamps-rebuilt").tobytes()
        now=page.evaluate("stats")
        assert old["textures"]==6
        assert old["buffers"]==now["buffers"] and old["textures"]==now["textures"],(old,now)
        end=page.evaluate("""()=>{dispatchEvent(new PageTransitionEvent("pagehide"));return stats;}""")
        print("lifetime",old,now,end)
        assert end==dict(devices=2,closed=2,buffers=0,textures=0)
        page.evaluate(r"""async()=>{
          const {litTarget,checkSurfaceLimits,checkFullLimits,litShader}=await import("./lit.js");
          const device=await (await navigator.gpu.requestAdapter()).requestDevice();
          const {maxSampledTexturesPerShaderStage,maxBindingsPerBindGroup,maxStorageBuffersPerShaderStage}=device.limits;
          console.log("paint device limits",maxSampledTexturesPerShaderStage,maxBindingsPerBindGroup,maxStorageBuffersPerShaderStage);
          checkSurfaceLimits(device.limits);
          async function reject(fn,why) {
            try { await fn(); } catch(e) { if (e.message.includes(why)) return; throw e; }
            throw Error("Expected "+why);
          }
          await reject(()=>checkSurfaceLimits({maxBindingsPerBindGroup:13,maxSampledTexturesPerShaderStage:4}),"maxSampledTextures");
          await reject(()=>litShader("data:text/html,<html>"),"Expected WGSL");
          const bind=new Uint8Array(144), morph=new Float32Array(48);
          for (let i=0;i<3;i++) {
            new DataView(bind.buffer).setFloat32(i*48+28,1,true);
            morph[7*i+6]=1;
          }
          const normal={width:1,height:1,rgba:new Uint8Array([128,128,255,255])};
          const code=await litShader();
          const open=opts=>litTarget(document.createElement("canvas"),device,code,
            new Uint32Array([0,1,2]),3,1,3,0,{bind,joints:1,frames:true,morph,normal,
              atlas:{...normal,format:"rgba8unorm-srgb"},...opts});
          await reject(()=>open({metallicRoughness:{...normal,format:"rgba8unorm-srgb"}}),"metallicRoughness");
          await reject(()=>open({emissive:{...normal,format:"rgba8unorm"}}),"emissive");
          await reject(()=>open({emissive:{...normal,width:2}}),"emissive");
          const fallback=await open({});
          if (fallback.initialBytes!==364) throw Error("Missing fallback bytes "+fallback.initialBytes);
          const packet=new Uint8Array(592);
          const view=new DataView(packet.buffer);
          view.setFloat32(92,4,true);
          view.setFloat32(588,1,true);
          view.setFloat32(572,1.1,true);
          await reject(()=>fallback.submit(8,8,packet,new Uint8Array()),"Invalid fog profile");
          await reject(()=>fallback.submit(8,8,packet.subarray(0,448),new Uint8Array()),"Invalid fog size");
          const lamps=new Uint8Array(640);
          const block=new DataView(lamps.buffer);
          block.setFloat32(92,5,true);
          block.setFloat32(136,17,true);
          await reject(()=>fallback.submit(8,8,lamps,new Uint8Array()),"Invalid lamp count");
          block.setFloat32(136,1,true);
          await reject(()=>fallback.submit(8,8,lamps,new Uint8Array()),"Invalid lamp row");
          const shadow=new Uint8Array(1376);
          const config=new DataView(shadow.buffer);
          config.setFloat32(92,7,true);
          config.setFloat32(136,1,true);
          await reject(()=>fallback.submit(8,8,shadow,new Uint8Array()),"Invalid spot slot");
          const full=new Uint8Array(1424);
          const fullView=new DataView(full.buffer);
          fullView.setFloat32(92,13,true);
          fullView.setFloat32(136,17,true);
          await reject(()=>fallback.submit(8,8,full,new Uint8Array()),"Full lights disabled");
          fallback.close();
          checkFullLimits(device.limits);
          await reject(()=>checkFullLimits({maxBindingsPerBindGroup:14,maxSampledTexturesPerShaderStage:5,
            maxSamplersPerShaderStage:1,maxUniformBufferBindingSize:11519,maxStorageBuffersPerShaderStage:5,
            maxComputeInvocationsPerWorkgroup:64,maxComputeWorkgroupSizeX:64,maxUniformBuffersPerShaderStage:2}),
            "maxUniformBufferBindingSize");
          const bank=await open({fullLights:true});
          await reject(()=>bank.submit(8,8,full.subarray(0,1376),new Uint8Array()),"Invalid full light size");
          await reject(()=>bank.submit(8,8,full,new Uint8Array()),"Invalid lamp row");
          fullView.setFloat32(136,257,true);
          await reject(()=>bank.submit(8,8,full,new Uint8Array()),"Invalid lamp count");
          bank.close();
          const dual=await open({spotShadow:true});
          await reject(()=>dual.submit(8,8,shadow,new Uint8Array()),"Invalid spot projection");
          config.setFloat32(140,1,true);
          await reject(()=>dual.submit(8,8,shadow,new Uint8Array()),"Invalid spot slot");
          const receiver=new Uint8Array(2944);
          const lists=new DataView(receiver.buffer);
          lists.setFloat32(92,9,true);
          lists.setUint32(156,2,true);
          lists.setFloat32(1376,1,true);
          lists.setFloat32(1384,1,true);
          await reject(()=>dual.submit(8,8,receiver,new Uint8Array()),"Invalid receiver mask");
          lists.setFloat32(1384,2,true);
          lists.setFloat32(1388,17,true);
          await reject(()=>dual.submit(8,8,receiver,new Uint8Array()),"Invalid receiver mask");
          lists.setFloat32(1388,1,true);
          await reject(()=>dual.submit(8,8,receiver,new Uint8Array()),"Invalid lamp row");
          dual.close();
          try {
            await litTarget(document.createElement("canvas"),device,"@vertex fn broken() {\nlet x = ; }",
              new Uint32Array([0,1,2]),3,1,3,0);
            throw Error("Expected shader rejection");
          } catch(e) { if (!e.message.includes("lit.wgsl 2:")) throw e; }
          finally { device.destroy(); }
        }""")
    if mesh == "cooked":
        for artifact in ("clip.bmas","material.json"):
            data=bytearray((out.parent/"web"/"cooked"/artifact).read_bytes())
            if artifact.endswith("json"):
                data=data.replace(b"linear",b"broken")
            else:
                data[-1]^=1
            pattern="**/cooked/"+artifact
            page.route(pattern,lambda route:route.fulfill(body=bytes(data)))
            page.reload()
            page.get_by_text("Invalid cooked rig or texture",exact=True).wait_for()
            page.unroute(pattern)
    if mesh in ("morph","frames"):
        page.evaluate("""async()=>{
          const {litTarget}=await import("./lit.js");
          const adapter=await navigator.gpu.requestAdapter(), device=await adapter.requestDevice();
          const code=await (await fetch("./lit.wgsl")).text(), canvas=document.createElement("canvas");
          const bind=new Uint8Array(144);
          for (let i=0;i<3;i++) new DataView(bind.buffer).setFloat32(i*48+28,1,true);
          const open=(morph,initialLimit=196,frames=false)=>litTarget(canvas,device,code,
            new Uint32Array([0,1,2]),3,1,3,0,{bind,joints:1,morph,frames,initialLimit,frameLimit:164});
          const reject=async fn=>{
            try { await fn(); } catch(error) { if (error instanceof RangeError) return; throw error; }
            throw Error("Expected device preflight rejection");
          };
          const delta=new Float32Array(9).fill(1);
          await reject(()=>open(delta.subarray(1)));
          await reject(()=>open(new Float32Array(9).fill(Infinity)));
          await reject(()=>open(delta,195));
          const target=await open(delta);
          const view=new Uint8Array(112);
          new Uint32Array(view.buffer,96,4).set([3,1,0,1]);
          const rows=new Float32Array([1,0,0,0,0,1,0,0,0,0,1,0]);
          const draw=weights=>target.submit(16,16,view,new Uint8Array(),new Uint8Array(rows.buffer),weights);
          await reject(()=>draw(new Float32Array([NaN])));
          await reject(()=>draw(null));
          draw(new Float32Array([-0.5]));
          await reject(()=>target.readVertices(47));
          const before=target.readVertices(48);
          draw(new Float32Array([1.25]));
          const first=await before, second=await target.readVertices(48);
          if (new DataView(first.buffer).getFloat32(0,true)!==-0.5 ||
              new DataView(second.buffer).getFloat32(0,true)!==1.25) throw Error("Snapshot ordering");
          await reject(()=>target.readVertices(144,true));
          target.close();
          const frames=new Float32Array(48);
          for(let i=0;i<3;i++) frames.set([0,0,1,1,0,0,1],7*i);
          await reject(()=>open(frames.subarray(1),352,true));
          frames[6]=0;
          await reject(()=>open(frames,352,true));
          frames[6]=1;
          const full=await open(frames,352,true);
          const drawFrame=()=>full.submit(16,16,view,new Uint8Array(),new Uint8Array(rows.buffer),new Float32Array(1));
          await reject(drawFrame);
          new Float32Array(view.buffer)[23]=2;
          rows[0]=-2;
          drawFrame();
          await reject(()=>full.readVertices(143,true));
          const reflected=new Float32Array((await full.readVertices(144,true)).buffer);
          if(reflected[14]!==1 || reflected[16]!==-1 || reflected[19]!==-1) throw Error("Reflection");
          rows[0]=0;
          drawFrame();
          const singular=new Float32Array((await full.readVertices(144,true)).buffer);
          if(singular.subarray(12).some(v=>v!==0)) throw Error("Stale frame after singular blend");
          full.close();
          device.destroy();
        }""")
    assert not errors, errors
    browser.close()
server.shutdown()
