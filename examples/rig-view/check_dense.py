"""Compare real compositor frames for full and retained camera submission."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import json
import sys

pixels="--pixels" in sys.argv
crowd="--crowd" in sys.argv
moving=crowd or pixels or "--moving" in sys.argv
mode="pixels" if pixels else "moving" if moving else "dense"

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[2]/"target/rig-view"
server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(root/"web")))
Thread(target=server.serve_forever,daemon=True).start()
rows=[]
quality=[]
with sync_playwright() as runner:
    browser=runner.chromium.launch(executable_path="/usr/bin/chromium",args=[
        "--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader",
        "--use-angle=vulkan","--enable-unsafe-swiftshader"])
    page=browser.new_page(viewport={"width":440,"height":520})
    errors=[]
    page.on("pageerror",lambda error:errors.append(str(error)))
    base=f"http://127.0.0.1:{server.server_port}/compact.html?{mode}"
    if crowd:
        mode="crowd"
        page.add_init_script("""{
          const live=new Map();
          for(const [type,method,resource] of [
            [GPUAdapter,"requestDevice",GPUDevice],[GPUDevice,"createBuffer",GPUBuffer],
            [GPUDevice,"createTexture",GPUTexture],[GPUDevice,"createQuerySet",GPUQuerySet]]) {
            const create=type.prototype[method],destroy=resource.prototype.destroy;
            type.prototype[method]=function(...args){
              const result=create.apply(this,args);
              if(method==="requestDevice") result.then(x=>live.set(x,method));
              else live.set(result,method);
              return result;
            };
            resource.prototype.destroy=function(...args){
              live.delete(this);
              return destroy.apply(this,args);
            };
          }
          window.resources=()=>[...live.values()].sort();
        }""")
    page.goto(base+"&probe")
    page.wait_for_function("window.failure || typeof window.frame==='function'")
    assert not page.evaluate("window.failure"),page.locator("output").inner_text()
    lifetime=None
    for count in ([50,200] if crowd else [50,200,1000]):
        for nearby in ([count] if moving else [count,count//2]):
            n=nearby+int(nearby<count)
            for sample in range(4):
                tag=f"{mode}-{count}-{nearby}-{sample}"
                native=Image.frombytes("RGBA",(384,216),(root/f"{tag}.rgba").read_bytes()).convert("RGB")
                for side in range(2):
                    reuse=side^(sample%2)
                    result=page.evaluate("args=>frame(...args)",[count,nearby,sample*.08,reuse])
                    if crowd:
                        current=page.evaluate("resources()")
                        if lifetime is None:
                            lifetime=current
                            assert current.count("requestDevice")==1 and "createTexture" in current
                            assert "createBuffer" in current and current.count("createQuerySet")==int(len(result)==8)
                        assert current==lifetime
                    fine=result.pop(0) if pixels else nearby
                    if pixels:
                        assert fine==(count if not reuse else {50:[50]*4,200:[80,60,0,60],1000:[0]*4}[count][sample])
                    poses=min(n,120) if moving and (reuse or pixels) else n
                    expected=176+poses*1976+16*n if moving else 64 if reuse else 176+n*1976
                    assert result[0]==expected
                    rows.append([count,fine,sample,reuse,poses,*result])
                    path=root/f"{tag}-{reuse}.png"
                    page.screenshot(path=path,clip={"x":0,"y":0,"width":384,"height":216})
                    image=Image.open(path).convert("RGB")
                    if pixels:
                        ref=native
                        if reuse:
                            ref=Image.frombytes("RGBA",(384,216),(root/f"{tag}-lod.rgba").read_bytes()).convert("RGB")
                        assert max(x for _,x in ImageChops.difference(image,ref).getextrema())<=1,tag
                        if side:
                            import numpy as np
                            d=np.abs(np.asarray(first,dtype=int)-np.asarray(image,dtype=int))
                            changed=int((d.max(axis=2)>16).sum())
                            assert d.mean()<=1 and changed<=.02*384*216
                            quality.append([count,sample,round(float(d.mean()),5),changed,int(d.max())])
                        else:
                            first=image
                    elif side:
                        assert image.tobytes()==first.tobytes(),tag
                    else:
                        first=image
                        diff=ImageChops.difference(image,native)
                        assert max(x for _,x in diff.getextrema())<=1,(tag,diff.getextrema())
                if sample:
                    assert image.tobytes()!=previous.tobytes()
                previous=image
            print(tag,"passed",flush=True)
    if crowd:
        assert not errors and not page.evaluate("window.failure"),errors
        remaining=page.evaluate("()=>{dispatchEvent(new PageTransitionEvent('pagehide'));return resources()}")
        assert not remaining,remaining
        print("crowd resources",lifetime,"after close",remaining)
    page.goto(base)
    if pixels:
        page.get_by_text("LOD · 50 fine",exact=False).wait_for()
        page.get_by_role("button",name="200",exact=True).click()
        page.get_by_text("LOD · 80 fine",exact=False).wait_for()
        # Approach the same distance from both sides of the hysteresis band.
        for distance,fine in [(0.2,60),(.875,0),(.2,0),(0,80)]:
            page.locator("input").fill(str(distance))
            page.wait_for_function("!document.querySelector('input').disabled")
            assert f"LOD · {fine} fine" in page.locator("output").inner_text()
        page.get_by_text("Disable LOD",exact=True).click()
        page.get_by_text("Full detail · 200 fine",exact=False).wait_for()
        page.get_by_text("Next pose",exact=True).click()
        page.wait_for_function("!document.querySelector('input').disabled")
        (root/"pixels-quality.json").write_text(json.dumps(quality))
    elif moving:
        page.get_by_text("Shared poses ·",exact=False).wait_for()
        page.get_by_text("Disable sharing",exact=True).click()
        page.get_by_text("Full update",exact=False).wait_for()
    else:
        page.get_by_text("Full update",exact=False).wait_for()
        page.locator("input").fill("1")
        page.get_by_text("Camera only",exact=False).wait_for()
    if not pixels:
        page.get_by_text("Next pose",exact=True).click()
        page.get_by_text("Full update",exact=False).wait_for()
    assert not errors and not page.evaluate("window.failure"),errors
    browser.close()
server.shutdown()
(root/f"{mode}-web.json").write_text(json.dumps(rows))
