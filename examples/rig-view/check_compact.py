"""Validate real compositor pixels, commands and deformed positions on SwiftShader."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import json
import sys

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[2] / "target/rig-view"
server = ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(root/"web")))
Thread(target=server.serve_forever,daemon=True).start()
rows=[]
with sync_playwright() as runner:
    browser=runner.chromium.launch(executable_path="/usr/bin/chromium",args=[
        "--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader",
        "--use-angle=vulkan","--enable-unsafe-swiftshader"])
    page=browser.new_page(viewport={"width":440,"height":480})
    errors=[]
    page.on("pageerror",lambda error:errors.append(str(error)))
    page.on("console",lambda msg:print(msg.text[:180]))
    page.add_init_script("""{
      window.commands=[];
      for(const [proto,method] of [[GPUComputePassEncoder.prototype,"dispatchWorkgroups"],
                                    [GPURenderPassEncoder.prototype,"drawIndexed"]]){
        const original=proto[method];
        proto[method]=function(...args){
          commands.push([method,...args.slice(0,2)]);
          return original.apply(this,args);
        }
      }
    }""")
    dynamic="--dynamic" in sys.argv
    if dynamic:
        base=f"http://127.0.0.1:{server.server_port}/compact.html?live"
        page.goto(base+"&probe")
        page.wait_for_function("window.failure || typeof window.frame==='function'")
        assert not page.evaluate("window.failure")
        for index,count in [(0,50),(2,200)]:
            for sample,t in enumerate([0,.47,1,.13,.29,.56,.72,.91]):
                order=[0,1,3]
                if sample>=3:
                    k=sample%3
                    order=order[k:]+order[:k]
                elif index and not sample:
                    order.append(2)
                tag=f"dynamic-{count}-{sample}"
                for mode in order:
                    n,fine,filtered,prepare,done=page.evaluate("args=>frame(...args)",[index,mode,t,sample<3])
                    assert filtered==(mode in (1,2) or (mode==3 and (index==2 or not sample)))
                    if not filtered:
                        assert n==count
                    else:
                        assert n==50 if not index else 20<=n<=22
                    commands=page.evaluate("commands.splice(0)")
                    expected=([["dispatchWorkgroups",(n*3716+63)//64]]+
                              [["drawIndexed",12444,fine],["drawIndexed",6213,n-fine]]*2+
                              [["drawIndexed",6,1]])
                    assert 0<fine<n and commands==expected,commands
                    if sample>=3:
                        rows.append([count,sample,mode,n,fine,filtered,176+n*1976,prepare,done])
                        continue
                    path=root/f"{tag}-{mode}.png"
                    page.screenshot(path=path,clip={"x":0,"y":0,"width":384,"height":216})
                    image=Image.open(path).convert("RGB")
                    if not mode:
                        reference=image
                        native=Image.frombytes("RGBA",(384,216),(root/f"{tag}.rgba").read_bytes()).convert("RGB")
                        delta=ImageChops.difference(native,image)
                        assert max(x for _,x in delta.getextrema())<=1,(tag,delta.getextrema())
                    elif mode==2:
                        lost=sum(ImageChops.difference(reference,image).getchannel("R").histogram()[5:])
                        assert lost>10
                        print("lost_shadow_pixels",lost)
                    else:
                        assert image.tobytes()==reference.tobytes(),tag
                print(tag,"passed",flush=True)
        page.goto(base)
        page.get_by_text("21 / 200 submitted",exact=False).wait_for()
        page.locator("input").fill("1")
        page.get_by_text("22 / 200 submitted",exact=False).wait_for()
        page.get_by_text("Toggle compaction").click()
        page.get_by_text("Toggle compaction").click()
        page.get_by_text("200 / 200 submitted",exact=False).wait_for()
        assert not errors and not page.evaluate("window.failure"),errors
    else:
        page.goto(f"http://127.0.0.1:{server.server_port}/compact.html?probe")
        page.wait_for_function("window.failure || typeof window.frame==='function'")
        assert not page.evaluate("window.failure")
        for index,(count,near) in enumerate([(50,50),(50,0),(200,20),(1000,50)]):
            tag=f"compact-{count}-{near}"
            native=Image.frombytes("RGBA",(384,216),(root/f"{tag}.rgba").read_bytes()).convert("RGB")
            for sample in range(6):
                for side in range(2):
                    enabled=side^(sample%2)
                    n,prepare,done=page.evaluate("args=>frame(...args)",[index,enabled,sample*23,sample==0])
                    assert n==(near+int(0<near<count) if enabled else count)
                    commands=page.evaluate("commands.splice(0)")
                    expected=([["dispatchWorkgroups",(n*3716+63)//64],["drawIndexed",12444,n],
                               ["drawIndexed",12444,n]] if n else [])+[["drawIndexed",6,1]]
                    assert commands==expected,commands
                    if sample:
                        rows.append([count,near,sample,enabled,n,176+n*1976,prepare,done])
                        continue
                    filename=root/f"{tag}-{enabled}.png"
                    page.screenshot(path=filename,clip={"x":0,"y":0,"width":384,"height":216})
                    image=Image.open(filename).convert("RGB")
                    if enabled:
                        assert image.tobytes()==reference.tobytes(),tag
                    else:
                        reference=image
                        diff=ImageChops.difference(image,native)
                        assert max(x for _,x in diff.getextrema())<=1,(tag,diff.getextrema())
            if count==200:
                assert page.evaluate("i=>frame(i,2,0)",index)[0]==near
                page.evaluate("commands.splice(0)")
                path=root/"compact-camera-only.png"
                page.screenshot(path=path,clip={"x":0,"y":0,"width":384,"height":216})
                diff=ImageChops.difference(reference,Image.open(path).convert("RGB"))
                lost=sum(diff.getchannel("R").histogram()[5:])
                print("lost_shadow_pixels",lost)
                assert lost>10
            print(tag,"passed",flush=True)
        assert not errors and not page.evaluate("window.failure"),errors
        page.goto(f"http://127.0.0.1:{server.server_port}/compact.html")
        page.get_by_text("21 / 200 submitted",exact=False).wait_for()
        page.get_by_text("Toggle compaction").click()
        page.get_by_text("200 / 200 submitted",exact=False).wait_for()
        page.get_by_text("Next pose").click()
        page.wait_for_function("!document.querySelector('#pose').disabled")
        assert not errors and not page.evaluate("window.failure"),errors
    browser.close()
server.shutdown()
(root/("dynamic-web.json" if dynamic else "compact-web.json")).write_text(json.dumps(rows))
