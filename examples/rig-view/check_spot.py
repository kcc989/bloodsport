"""Paired depth tile proof on the installed renderer and actual app."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from statistics import median
from threading import Thread
import json

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

out = Path(__file__).resolve().parents[2] / "target/rig-view/spot"
report = {"max_error_rgb8": {}, "visibility": {}}


def oracle(name, side, tick):
    # Intersect light-to-floor segments with the CPU-deformed triangles.
    # No shader projection, depth values, or rasterizer used to classify rays.
    origin = np.array([side,3.5,-.8])
    xyz = np.fromfile(out/f"pose-{tick}.bin","<f4").reshape(-1,3)
    index = np.fromfile(out/"indices.bin","<u4").reshape(-1,3)
    matrices = (xyz[index]-origin).transpose(0,2,1)
    inverse = np.linalg.inv(matrices[np.abs(np.linalg.det(matrices))>1e-12])
    y,x = np.mgrid[228:528:5,20:940:5]
    # Leave a conservative hole for the foreground actor.
    valid = (x<376)|(x>584)
    eye = np.array([0,2.5,4.5])
    forward = np.array([0,-1.35,-4.5])
    forward /= np.linalg.norm(forward)
    right = np.array([1,0,0])
    up = np.cross(right,forward)
    ray = forward+((x[valid,None]+.5-480)*right+(270-y[valid,None]-.5)*up)/(270*2.45)
    segments = eye-ray*eye[1]/ray[:,1:2]-origin
    blocked = np.zeros(x.shape,dtype=bool)
    samples = []
    for start in range(0,len(segments),96):
        # Barycentrics divided by the ray parameter. Sum > 1 puts the
        # intersection strictly before the receiver.
        b = np.einsum("ijk,nk->nij",inverse,segments[start:start+96])
        a,c,d = b.transpose(2,0,1)
        samples.extend(((a>=0)&(c>=0)&(d>=0)&(a+c+d>1)).any(axis=1))
    blocked[valid] = samples
    Image.fromarray(np.where(valid,255*(~blocked),128).astype("uint8")).save(out/f"rays-{name}.png")
    mask = np.array(Image.open(out/f"mask-{name}.png"))[y,x,0]
    observed = valid & (mask<128)
    iou = (blocked&observed).sum()/(blocked|observed).sum()
    print(name,valid.sum(),blocked.sum(),observed.sum(),iou)
    report["visibility"][name] = dict(rays=int(valid.sum()),hits=int(blocked.sum()),
                                      pcf_hits=int(observed.sum()),iou=round(float(iou),5))
    assert blocked.sum()>200 and iou>.97
    return observed


handler = partial(SimpleHTTPRequestHandler,directory=str(out.parent/"web"))
server = ThreadingHTTPServer(("127.0.0.1",0),handler)
Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path="/usr/bin/chromium", args=[
        "--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader",
        "--use-angle=vulkan","--enable-unsafe-swiftshader"])
    page = browser.new_page(viewport={"width":960,"height":540})
    errors = []
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("console",lambda m:print(m.text[:200]))
    page.add_init_script("""{
      window.trace=[];
      window.stats={buffers:0,textures:0,devices:0,tiles:0};
      for(const [type,method,key,step] of [
        [GPUAdapter,"requestDevice","devices",1],[GPUDevice,"destroy","devices",-1],
        [GPUDevice,"createBuffer","buffers",1],[GPUBuffer,"destroy","buffers",-1],
        [GPUDevice,"createTexture","textures",1],[GPUTexture,"destroy","textures",-1]]) {
        const original=type.prototype[method];
        type.prototype[method]=function(...args){
          const result=original.apply(this,args);
          stats[key]+=step;
          if(method==="createTexture" && result.format==="depth32float" &&
             result.width===1024 && result.height===512) stats.tiles++;
          return result;
        };
      }
      const write=GPUQueue.prototype.writeBuffer,submit=GPUQueue.prototype.submit,
            draw=GPURenderPassEncoder.prototype.drawIndexed;
      let pending;
      GPUQueue.prototype.writeBuffer=function(...a){
        if([640,784,1360,1376].includes(a[2].byteLength))
          pending={size:a[2].byteLength,depth:[],start:performance.now()};
        return write.apply(this,a);
      };
      GPURenderPassEncoder.prototype.drawIndexed=function(...a){
        if(pending && a[0]===12444) pending.depth.push(a[4]??0);
        return draw.apply(this,a);
      };
      GPUQueue.prototype.submit=function(...a){
        window.queue=this;
        const row=pending;
        pending=null;
        const result=submit.apply(this,a);
        if(row) this.onSubmittedWorkDone().then(()=>trace.push({...row,ms:performance.now()-row.start}));
        return result;
      };
    }""")
    page.goto(f"http://127.0.0.1:{server.server_port}/?mesh=paint&shadow=512&spot")

    def settle():
        page.evaluate("""async()=>{for(let i=0;i<3;i++)
            await new Promise(r=>requestAnimationFrame(r)); await queue.onSubmittedWorkDone()}""")

    def pause():
        page.wait_for_function("document.querySelector('footer').innerText.includes('Move to orbit')")
        print(browser.version,page.locator("footer").inner_text())
        page.mouse.click(480,270)
        page.mouse.move(720,300)
        settle()

    def change(key, size=1376, shadows=True):
        page.evaluate("trace.length=0")
        if isinstance(key,int):
            page.mouse.move(key,300)
        else:
            page.keyboard.press(key)
        page.wait_for_function("trace.length>0",timeout=10000)
        row = page.evaluate("trace.at(-1)")
        assert row["size"]==size and row["depth"]==([] if not shadows else [1,0] if size==1376 else [0]),row
        return row["ms"]

    def capture(name):
        settle()
        path = out/f"{name}.png"
        page.screenshot(path=path,style="header,footer,nav{visibility:hidden}")
        native = Image.frombytes("RGBA",(960,540),(out/f"{name}.rgba").read_bytes())
        native.save(out/f"native-{name}.png")
        rgb = np.array(Image.open(path),dtype=int)[:,:,:3]
        peak = int(np.abs(rgb-np.array(native)[:,:,:3]).max())
        print(name,peak)
        assert peak<=1
        report["max_error_rgb8"][name] = peak
        return rgb

    pause()
    left = capture("left")
    page.screenshot(path=out/"controls.png")
    for key,name in [("d","mask-left"),("y","mask-right"),("d","right"),("d",None),
                     (1,"mask-step"),("d","step"),("f","fog"),("f",None),("y",None),(720,None)]:
        change(key)
        if name:
            capture(name)
    change("u",784)
    bypass = capture("bypass")
    change("s",784,False)
    off = capture("off")
    for label,a,b in [("spot",left,bypass),("sun",bypass,off)]:
        n = int(((b-a).max(axis=2)>4).sum())
        assert n>3000 and (b-a).min()>=-1,(label,n,(b-a).min())
        report[label+"_pixels"] = n
    change("s",784)
    change("u")
    times = []
    for count in [16,1,4]:
        change("l")
        for sample in range(7):
            for enabled in [0,1]:
                ms = change("u",1376 if enabled else 592+48*count)
                if sample:
                    times.append((count,sample,enabled,ms))
    page.set_viewport_size({"width":640,"height":400})
    page.wait_for_function("document.querySelector('canvas').width===640")
    settle()
    page.set_viewport_size({"width":960,"height":540})
    assert np.array_equal(left,capture("left"))
    page.keyboard.press("r")
    page.wait_for_function("stats.tiles===2")
    pause()
    assert np.array_equal(left,capture("left"))
    page.evaluate("dispatchEvent(new Event('pagehide'))")
    stats = page.evaluate("stats")
    print(stats, errors)
    assert not errors and stats==dict(tiles=2,devices=0,buffers=0,textures=0)
    report["lifecycle"] = stats
    report["chromium"] = browser.version
    browser.close()
server.shutdown()
native = [tuple(map(float,line.split()[1:])) for line in (out/"native.txt").read_text().splitlines()
          if line.startswith("spot ")]
for host,rows in [("chromium",times),("native",native)]:
    assert len(rows)==36
    report[host+"_samples_ms"] = {n:[[round(t,3) for count,_,enabled,t in rows
        if enabled==s and count==n] for s in [0,1]] for n in [1,4,16]}
    report[host+"_median_ms"] = {n:[round(median(t for count,_,enabled,t in rows
        if enabled==s and count==n),2) for s in [0,1]] for n in [1,4,16]}
left = oracle("left",-1.6,90)
right = oracle("right",1.6,90)
step = oracle("step",1.6,0)
assert (left!=right).sum()>1000 and (step!=right).sum()>100
print(report)
(out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
