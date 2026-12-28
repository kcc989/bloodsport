"""Exercise bounded selection and compare with an offline all-lights shader."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from statistics import median
from threading import Thread
import json

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

out = Path(__file__).resolve().parents[2]/"target/rig-view/many"
web = out.parent/"web"
report = {}
sources = {}
selected = {}
timings = [line.split()[1:] for line in (out/"native.txt").read_text().splitlines()
           if line.startswith("many ")]
assert len(timings)==40
for n in [64,256]:
    rows = np.fromfile(out/f"all-{n}-0-0.bin","<f4").reshape(n,12)
    # Always put the key at slot zero for the shadow lookup. Preserve the
    # original relative order of the rest in the untruncated reference.
    sources[n] = np.roll(rows,1,axis=0)
    p = rows[:,:3].astype(float)
    delta = p-np.clip(p,[-9,-2,-9],[9,6,9])
    scores = rows[:,4:7].max(axis=1)/(rows[:,3]+np.sum(delta*delta,axis=1))
    order = np.r_[n-1,np.argsort(-scores[:-1],kind="stable")]
    for k in [4,16]:
        for pose in (0,1):
            chosen = np.fromfile(out/f"selected-{n}-{k}-{pose}.bin","<f4").reshape(k,12)
            assert np.array_equal(rows[order[:k]],chosen)
        below = int((scores[:-1]<.002).sum())
        samples = [(float(cpu),float(draw)) for count,budget,_,cpu,draw in timings
                   if (int(count),int(budget))==(n,k)]
        assert len(samples)==10
        report[f"{n}/{k}"] = dict(indices=order[:k].tolist(),below=below,overflow=n-k-below,
            omitted_peak_sum=round(float(scores[order[k:]].sum()),6),
            native_prepare_us=round(median(v[0] for v in samples),3),
            native_queue_ms=round(median(v[1] for v in samples),3),native_samples=samples)

# Extend only the test page response. The production local and spot packet
# layout stays intact. All reference rows start after the projection.
def replace_once(path,old,new):
    text = (web/path).read_text()
    assert text.count(old)==1
    return text.replace(old,new)

wide_js = replace_once("lit.js","buffer(3232, GPUBufferUsage.UNIFORM)",
                        "buffer(13696, GPUBufferUsage.UNIFORM)")
wide_js = wide_js.replace("device.queue.writeBuffer(view, 0, constants);","""
    device.queue.writeBuffer(view, 0, constants);
    if(window.reference) {
      device.queue.writeBuffer(view,136,new Float32Array([reference.length/12]));
      device.queue.writeBuffer(view,1408,reference);
    }""")
wide_wgsl = replace_once("lit.wgsl","array<Strip,64>","array<Strip,282>").replace(
    "let lamp=view.strips[9u+i];",
    "let lamp=view.strips[select(9u,26u,view.point.z>16.)+i];")

server = ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(web)))
Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path="/usr/bin/chromium",args=[
        "--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader",
        "--use-angle=vulkan","--enable-unsafe-swiftshader"])
    report["chromium"] = browser.version
    for wide in [False,True]:
        page = browser.new_page(viewport={"width":512,"height":288})
        errors = []
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.on("console",lambda m:print(m.text[:180]))
        if wide:
            page.route("**/lit.js",lambda r:r.fulfill(body=wide_js,content_type="text/javascript"))
            page.route("**/lit.wgsl",lambda r:r.fulfill(body=wide_wgsl,content_type="text/plain"))
        page.add_init_script("""{
          window.trace=[];
          window.live={buffers:0,textures:0,devices:0};
          for (const [type,method,key,step] of [
            [GPUAdapter,"requestDevice","devices",1],[GPUDevice,"destroy","devices",-1],
            [GPUDevice,"createBuffer","buffers",1],[GPUBuffer,"destroy","buffers",-1],
            [GPUDevice,"createTexture","textures",1],[GPUTexture,"destroy","textures",-1]]) {
            const fn=type.prototype[method];
            type.prototype[method]=function(...args){
              const value=fn.apply(this,args); live[key]+=step; return value;
            };
          }
          let start;
          const write=GPUQueue.prototype.writeBuffer,submit=GPUQueue.prototype.submit;
          GPUQueue.prototype.writeBuffer=function(...args){
            if(args[2].byteLength===1376) start=performance.now();
            return write.apply(this,args);
          };
          GPUQueue.prototype.submit=function(...args){
            const before=start;
            start=undefined;
            window.queue=this;
            const result=submit.apply(this,args);
            if(before!==undefined) this.onSubmittedWorkDone().then(()=>trace.push(performance.now()-before));
            return result;
          };
        }""")
        page.goto(f"http://127.0.0.1:{server.server_port}/?mesh=paint&shadow=512&many")

        def settle():
            page.evaluate("""async()=>{for(let i=0;i<3;i++) await new Promise(r=>requestAnimationFrame(r));
                                       await queue.onSubmittedWorkDone()}""")

        def change(key):
            page.evaluate("trace.length=0")
            if isinstance(key,int):
                page.mouse.move(key,144)
            else:
                page.keyboard.press(key)
            page.wait_for_function("trace.length>0")
            return page.evaluate("trace.at(-1)")

        def capture(name):
            settle()
            path=out/f"{name}.png"
            page.screenshot(path=path,style="header,footer,nav{visibility:hidden}")
            return np.array(Image.open(path),dtype=int)[:,:,:3]

        page.wait_for_function("document.querySelector('footer').innerText.includes('Move to orbit')")
        print(page.locator("footer").inner_text())
        page.mouse.click(256,144)
        page.mouse.move(384,144)
        settle()
        for n in [64,256]:
            if n==256:
                change("c")
            for pose in [0,1]:
                if pose:
                    change("ArrowRight")
                    change(1)
                if wide:
                    # Start every wide run with an ordinary 4-light control.
                    control=capture(f"control-{n}-{pose}")
                    assert np.abs(control-selected[n,4,pose]).max()<=1
                    page.evaluate("rows=>{window.reference=new Float32Array(rows)}",sources[n].ravel().tolist())
                    change("l")
                    samples=[change("l") for _ in range(5)]
                    full=capture(f"full-{n}-{pose}")
                    page.evaluate("window.reference=null")
                    report[f"full-{n}-{pose}"]=dict(browser_ms=samples)
                    for k in [4,16]:
                        diff=np.abs(full-selected[n,k,pose])
                        assert diff.mean()<(3.1 if k==4 else 1.9)
                        assert diff.max()>1 and (full-selected[n,k,pose]).min()>=-1
                        report[f"{n}/{k}"][f"pose{pose}"]=dict(
                            mae_rgb8=round(float(diff.mean()),4),peak=int(diff.max()),
                            p95=int(np.percentile(diff,95)),pixels_over_4=int((diff.max(axis=2)>4).sum()))
                        print(n,k,pose,report[f"{n}/{k}"][f"pose{pose}"])
                    assert report[f"{n}/16"][f"pose{pose}"]["mae_rgb8"]<report[f"{n}/4"][f"pose{pose}"]["mae_rgb8"]
                else:
                    for k in [4,16]:
                        actual=capture(f"selected-{n}-{k}-{pose}")
                        native=Image.frombytes("RGBA",(512,288),(out/f"rgb-{n}-{k}-{pose}.bin").read_bytes())
                        native.save(out/f"native-{n}-{k}-{pose}.png")
                        error=int(np.abs(actual-np.array(native)[:,:,:3]).max())
                        assert error<=1,(n,k,pose,error)
                        selected[n,k,pose]=actual
                        report[f"{n}/{k}"][f"native_peak{pose}"]=error
                        if k==4:
                            change("l")
                    change("l")
                    change("l")
                    for _ in range(5):
                        for k in (16,1,4):
                            t=change("l")
                            if k!=1:
                                report[f"{n}/{k}"].setdefault("browser_samples_ms",[]).append(round(t,3))
                if pose:
                    change("Home")
                    change(384)
        if not wide:
            page.set_viewport_size({"width":640,"height":400})
            settle()
            page.set_viewport_size({"width":512,"height":288})
            assert np.array_equal(capture("restored"),selected[256,4,0])
            page.keyboard.press("r")
            page.wait_for_function("document.querySelector('footer').innerText.includes('Move to orbit')")
            page.mouse.click(256,144)
            page.mouse.move(384,144)
            assert np.array_equal(capture("rebuilt"),selected[64,4,0])
        page.evaluate("dispatchEvent(new Event('pagehide'))")
        assert not errors and page.evaluate("Object.values(live).every(v=>v===0)"),errors
        page.close()
    browser.close()
server.shutdown()
for n in [64,256]:
    for k in [4,16]:
        row=report[f"{n}/{k}"]
        row["browser_median_ms"]=round(median(row["browser_samples_ms"]),2)
        print(n,k,row["native_prepare_us"],row["native_queue_ms"],row["browser_median_ms"])
(out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
