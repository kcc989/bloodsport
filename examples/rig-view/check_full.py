"""Production full-light rendering. Run after the separate --many oracle."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from statistics import median
from threading import Thread
import json

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

out=Path(__file__).resolve().parents[2]/"target/rig-view/many"
baseline=json.loads((out/"report.json").read_text())
report={}
for n in (64,256):
    rows=[line.split() for line in (out/"full.txt").read_text().splitlines()
          if line.startswith(f"full {n} ")]
    assert len(rows)==4 and all(int(r[2])==1376+48*(n-16)+2040 for r in rows)
    report[n]=dict(transfer=int(rows[0][2]),native_cpu_us=[float(r[3]) for r in rows],
                   native_ms=[float(r[4]) for r in rows],captures={},
                   shared16_ms={k:baseline[f"many/{n}/16"][k] for k in ("native_queue_ms","browser_median_ms")})

server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(out.parent/"web")))
Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path="/usr/bin/chromium",args=[
        "--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader",
        "--use-angle=vulkan","--enable-unsafe-swiftshader"])
    report["chromium"]=browser.version
    page=browser.new_page(viewport={"width":512,"height":288})
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("console",lambda msg:print(msg.text[:210]))
    page.add_init_script("""{
      window.live={buffers:0,textures:0,devices:0};
      window.trace=[];
      window.banks=0;
      for(const [type,method,key,step] of [
        [GPUAdapter,"requestDevice","devices",1],[GPUDevice,"destroy","devices",-1],
        [GPUDevice,"createBuffer","buffers",1],[GPUBuffer,"destroy","buffers",-1],
        [GPUDevice,"createTexture","textures",1],[GPUTexture,"destroy","textures",-1]]) {
        const fn=type.prototype[method];
        type.prototype[method]=function(...args){
          const value=fn.apply(this,args);
          if(method==="createBuffer" && value.size===11520 &&
             (value.usage&GPUBufferUsage.UNIFORM)) banks++;
          live[key]+=step;
          return value;
        };
      }
      const write=GPUQueue.prototype.writeBuffer,submit=GPUQueue.prototype.submit,
            draw=GPURenderPassEncoder.prototype.drawIndexed;
      let row;
      GPUQueue.prototype.writeBuffer=function(...args){
        const bytes=args[2].byteLength;
        if(bytes===1376) row={start:performance.now(),extra:0,draws:0};
        if(row && args[0].size===11520 && (args[0].usage&GPUBufferUsage.UNIFORM)) row.extra+=bytes;
        return write.apply(this,args);
      };
      GPURenderPassEncoder.prototype.drawIndexed=function(...args){
        if(row) row.draws++;
        return draw.apply(this,args);
      };
      GPUQueue.prototype.submit=function(...args){
        window.queue=this;
        const entry=row;
        row=null;
        const result=submit.apply(this,args);
        if(entry) this.onSubmittedWorkDone().then(()=>trace.push({...entry,ms:performance.now()-entry.start}));
        return result;
      };
    }""")
    page.goto(f"http://127.0.0.1:{server.server_port}/?mesh=paint&shadow=512&many&exact")

    def settle():
        page.evaluate("""async()=>{for(let i=0;i<3;i++) await new Promise(r=>requestAnimationFrame(r));
                                   await queue.onSubmittedWorkDone()}""")

    def pause():
        page.wait_for_function("document.querySelector('footer').innerText.includes('Move to orbit')")
        print(page.locator("footer").inner_text())
        page.mouse.click(256,144)
        page.mouse.move(384,144)
        settle()

    def change(key,n=0,draws=9):
        page.evaluate("trace.length=0")
        if isinstance(key,int):
            page.mouse.move(key,144)
        else:
            page.keyboard.press(key)
        page.wait_for_function("trace.length>0",timeout=60000)
        row=page.evaluate("trace.at(-1)")
        assert row["extra"]==max(0,n-16)*48 and row["draws"]==draws,row
        return round(row["ms"],3)

    def capture(n,pose):
        settle()
        path=out/f"production-{n}-{pose}.png"
        page.screenshot(path=path,style="header,footer,nav{visibility:hidden}")
        rgb=np.array(Image.open(path),dtype=int)[:,:,:3]
        native=Image.frombytes("RGBA",(512,288),(out/f"full-{n}-0-{pose}.bin").read_bytes())
        native.save(out/f"native-production-{n}-{pose}.png")
        stats=dict(native_peak=int(np.abs(rgb-np.array(native)[:,:,:3]).max()))
        if pose<2:
            reference=np.array(Image.open(out/f"full-{n}-{pose}.png"),dtype=int)[:,:,:3]
            delta=np.abs(rgb-reference)
            stats.update(reference_peak=int(delta.max()),reference_mae=float(delta.mean()))
        report[n]["captures"][pose]=stats
        print(n,pose,stats)
        assert max(stats.values())<=1
        return rgb

    pause()
    for n in (64,256):
        if n==256:
            change("c")
        change("a",n)
        first=capture(n,0)
        times=[]
        for _ in range(4):
            change("a")
            times.append(change("a",n))
        report[n]["browser_ms"]=times
        change("ArrowRight",n)
        change(1,n)
        capture(n,1)
        change("Home",n)
        change(384,n)
        if n==64:
            change("f",n)
            fog=capture(n,2)
            change("u",n,8)
            clear_fog=capture(n,4)
            change("f",n,8)
            clear=capture(n,3)
            assert np.abs(clear-clear_fog).max()>10 and np.abs(fog-clear_fog).max()>10
            assert np.abs(clear-first).max()>10
            change("u",n)
            page.set_viewport_size({"width":384,"height":216})
            settle()
            page.set_viewport_size({"width":512,"height":288})
            assert np.array_equal(first,capture(n,0))
            change("a")
            page.keyboard.press("r")
            page.wait_for_function("banks===2")
            pause()
            change("a",n)
            assert np.array_equal(first,capture(n,0))
        change("a")
        settle()
        assert page.evaluate("live.buffers===8 && live.devices===1 && banks===2")
    page.evaluate("dispatchEvent(new Event('pagehide'))")
    report["closed"]=page.evaluate("live")
    assert not errors and not any(report["closed"].values()),(errors,report["closed"])
    browser.close()
server.shutdown()
for n in (64,256):
    print(n,*(median(report[n][k]) for k in ("native_cpu_us","native_ms","browser_ms")))
(out/"production.json").write_text(json.dumps(report,indent=2)+"\n")
