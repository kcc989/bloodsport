"""Verify a standalone Studio installation on native Vulkan and browser WebGPU."""
import base64
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
from threading import Thread
import wave

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parent
os.chdir(root)
wgpu=Path(os.environ["WGPU_HOME"]).resolve()
lock=json.loads(Path("sdk/sdk.lock.json").read_text())
assert set(lock["packages"])==set(json.loads(Path("web/conformance.json").read_text())["packages"])
assert lock["gfx_adapters"]==["commands","outline"]
subprocess.run(["sha256sum","--quiet","-c","sources.sha256"],check=True)
for path in ("backends/gfx-web/commands.js","backends/gfx-web/readback.js",
             "packages/gfx/shadow.wgsl","packages/gfx/outline.wgsl"):
    assert Path("sdk",path).read_bytes()==Path("web",Path(path).name).read_bytes(),path
subprocess.run(["clang","-O2","-std=c23","-Isdk/backends/gfx-wgpu","-Isdk/vendor/bloodshot/src/linux",
    "--embed-dir=web","-I"+str(wgpu/"include"),"capture.c","-L.","-ltrace","-L"+str(wgpu/"lib"),
    "-lwgpu_native","-o","capture"],check=True)
libs=":".join([str(root),str(wgpu/"lib"),os.getenv("LD_LIBRARY_PATH","")])
log=subprocess.check_output(["./capture"],env={**os.environ,"LD_LIBRARY_PATH":libs},text=True,timeout=120)
print(log)
def values(key):
    return [int(s.split()[1]) for s in log.splitlines() if s.startswith(key+" ")]
rows=np.fromfile("motion.bin","<f4").reshape(120,12)
pcm=np.fromfile("impact.f32","<f4").reshape(4800,2)
assert np.isfinite(rows).all() and np.isfinite(pcm).all()
assert values("landing")==[44] and rows[44,7]==1 and (rows[12:44,3]==0).all()
assert rows[28,1]>.3 and rows[3,4]<0<rows[92,4]
assert 0<np.max(np.abs(pcm))<1 and np.linalg.norm(pcm[:,0])>np.linalg.norm(pcm[:,1])
with wave.open("impact.wav","wb") as out:
    out.setparams((2,2,48000,0,"NONE","not compressed"))
    out.writeframes((pcm*32767).astype("<i2").tobytes())

def check(page):
    info=page.evaluate("studio.report()")
    assert info["landing"]==44
    assert np.array_equal(np.asarray(info["rows"],"<f4"),rows.flatten())
    assert np.array_equal(np.asarray(info["pcm"],"<f4"),pcm.flatten())
    page.screenshot(path="studio.png",full_page=True)
    captures=[]
    diff=[]
    milliseconds=[]
    for i,tick in enumerate([3,28,44,92,28,28]):
        page.locator("#ink").fill("0" if i==4 else "2")
        page.locator("#exposure").fill("225" if i==5 else "100")
        ms=page.evaluate("""async t=>{
            await studio.wait();
            const start=performance.now();
            studio.draw(t);
            await studio.wait();
            return performance.now()-start;
        }""",tick)
        milliseconds.append(round(ms,3))
        a=Image.frombytes("RGBA",(768,512),Path(f"frame-{i}.rgba").read_bytes()).convert("RGB")
        uri=page.evaluate("t=>{studio.draw(t);return document.querySelector('canvas').toDataURL()}",tick)
        b=Image.open(BytesIO(base64.b64decode(uri.split(",")[1]))).convert("RGB")
        a.save(f"native-{i}.png")
        b.save(f"browser-{i}.png")
        assert a.size==b.size
        delta=np.abs(np.asarray(a,int)-np.asarray(b,int))
        diff.append(int(delta.max()))
        print("capture",i,diff[-1],delta.mean())
        assert diff[-1]<=1 and np.std(np.asarray(a))>20
        captures.append(np.asarray(a,int))
    changed=[int((np.abs(captures[1]-c).max(axis=2)>8).sum()) for c in captures]
    assert min(changed[0],changed[2],changed[3])>10000 and changed[4]>500 and changed[5]>200000
    page.select_option("#jump","120")
    assert page.evaluate("studio.report().landing===0 && studio.report().pcm.every(v=>v===0)")
    page.select_option("#jump","52")
    later=page.evaluate("studio.report()")
    assert later["landing"]==84 and np.linalg.norm(later["pcm"][1::2])>np.linalg.norm(later["pcm"][::2])
    page.click("#reset")
    assert page.evaluate("studio.report().rows")==info["rows"]
    page.click("#replay")
    page.wait_for_function("window.sounds.length===1")
    page.wait_for_function("document.querySelector('#tick').valueAsNumber===119")
    assert np.array_equal(np.array(page.evaluate("sounds[0]"),"<f4"),pcm.flatten())
    page.uncheck("#sound")
    page.click("#replay")
    page.wait_for_function("document.querySelector('#tick').valueAsNumber<119")
    page.click("#play")
    assert page.evaluate("sounds.length===1 && studio.live()[0]===12")
    page.evaluate("studio.close(); studio.close()")
    page.wait_for_function('studio.live()[2]==="closed"')
    assert page.evaluate("studio.live().slice(0,2)")==[0,0]
    assert page.evaluate("counts.every(v=>v===0)"),page.evaluate("counts")
    return dict(native_prepare_ns=values("prepare_ns")[0],native_timeline_ns=values("timeline_ns")[0],
        native_draw_ns=values("draw_ns"),browser_prepare_ms=info["importMs"],
        browser_timeline_ms=info["simulationMs"],browser_draw_ms=milliseconds,
        rgb8_max=diff,changed_pixels=changed,landing_ticks=[44,84])

errors=[]
with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory="web")) as server, sync_playwright() as pw:
    Thread(target=server.serve_forever,daemon=True).start()
    try:
        browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"),args=[
            "--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader",
            "--use-angle=vulkan","--enable-unsafe-swiftshader"])
        page=browser.new_page(viewport={"width":1240,"height":760})
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.on("console",lambda msg:errors.append(msg.text) if msg.type=="error" else None)
        page.add_init_script("""{
            window.counts=[0,0,0];
            for(const [obj,method,i,k] of [[GPUAdapter,"requestDevice",0,1],[GPUDevice,"destroy",0,-1],
                [GPUDevice,"createBuffer",1,1],[GPUBuffer,"destroy",1,-1],
                [GPUDevice,"createTexture",2,1],[GPUTexture,"destroy",2,-1]]){
                const next=obj.prototype[method];
                obj.prototype[method]=function(...args){const r=next.apply(this,args);counts[i]+=k;return r};
            }
            window.sounds=[];
            const start=AudioBufferSourceNode.prototype.start;
            AudioBufferSourceNode.prototype.start=function(...args){
                const l=this.buffer.getChannelData(0),r=this.buffer.getChannelData(1);
                sounds.push(Array.from(l,(v,i)=>[v,r[i]]).flat());
                return start.apply(this,args);
            };
        }""")
        page.goto(f"http://127.0.0.1:{server.server_port}")
        page.wait_for_function("window.studio || !document.querySelector('#state').value.startsWith('Preparing')")
        assert not errors and page.evaluate("!!window.studio"), (errors,page.locator("#state").inner_text())
        report=check(page)
        assert not errors,errors
        report.update(chromium=browser.version,revision=lock["revision"],archive_sha256=lock["archive_sha256"])
        Path("report.json").write_text(json.dumps(report,indent=2)+"\n")
        print(report)
        browser.close()
    finally:
        server.shutdown()
