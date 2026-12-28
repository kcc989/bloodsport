"""Compare real compositor frames for full and retained camera submission."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import json
import sys

moving="--moving" in sys.argv
mode="moving" if moving else "dense"

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[2]/"target/rig-view"
server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(root/"web")))
Thread(target=server.serve_forever,daemon=True).start()
rows=[]
with sync_playwright() as runner:
    browser=runner.chromium.launch(executable_path="/usr/bin/chromium",args=[
        "--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader",
        "--use-angle=vulkan","--enable-unsafe-swiftshader"])
    page=browser.new_page(viewport={"width":440,"height":520})
    errors=[]
    page.on("pageerror",lambda error:errors.append(str(error)))
    base=f"http://127.0.0.1:{server.server_port}/compact.html?{mode}"
    page.goto(base+"&probe")
    page.wait_for_function("window.failure || typeof window.frame==='function'")
    assert not page.evaluate("window.failure"),page.locator("output").inner_text()
    for count in [50,200,1000]:
        for nearby in ([count] if moving else [count,count//2]):
            n=nearby+int(nearby<count)
            for sample in range(4):
                tag=f"{mode}-{count}-{nearby}-{sample}"
                native=Image.frombytes("RGBA",(384,216),(root/f"{tag}.rgba").read_bytes()).convert("RGB")
                for side in range(2):
                    reuse=side^(sample%2)
                    result=page.evaluate("args=>frame(...args)",[count,nearby,sample*.08,reuse])
                    poses=min(n,120) if moving and reuse else n
                    expected=176+poses*1976+16*n if moving else 64 if reuse else 176+n*1976
                    assert result[0]==expected
                    rows.append([count,nearby,sample,reuse,poses,*result])
                    path=root/f"{tag}-{reuse}.png"
                    page.screenshot(path=path,clip={"x":0,"y":0,"width":384,"height":216})
                    image=Image.open(path).convert("RGB")
                    if side:
                        assert image.tobytes()==first.tobytes(),tag
                    else:
                        first=image
                        diff=ImageChops.difference(image,native)
                        assert max(x for _,x in diff.getextrema())<=1,(tag,diff.getextrema())
                if sample:
                    assert image.tobytes()!=previous.tobytes()
                previous=image
            print(tag,"passed",flush=True)
    page.goto(base)
    if moving:
        page.get_by_text("Shared poses ·",exact=False).wait_for()
        page.get_by_text("Disable sharing",exact=True).click()
        page.get_by_text("Full update",exact=False).wait_for()
    else:
        page.get_by_text("Full update",exact=False).wait_for()
        page.locator("input").fill("1")
        page.get_by_text("Camera only",exact=False).wait_for()
    page.get_by_text("Next pose",exact=True).click()
    page.get_by_text("Full update",exact=False).wait_for()
    assert not errors and not page.evaluate("window.failure"),errors
    browser.close()
server.shutdown()
(root/f"{mode}-web.json").write_text(json.dumps(rows))
