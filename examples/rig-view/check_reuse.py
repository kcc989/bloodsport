"""Compare ordinary rig viewer submissions with a forced full reference."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from statistics import median
from threading import Thread

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

out=Path(__file__).resolve().parents[2]/"target/rig-view"
rows=[]
for line in (out/"reuse.log").read_text().splitlines():
    if line.startswith("reuse "):
        _,n,step,use,b,prep,encode,total,*ticks=line.split()
        rows.append(("native",int(n),int(step),int(use),int(b),float(prep)+float(encode),float(total),*map(float,ticks)))
assert len(rows)==90

# Pause only the application's animation clock. Real WASM preparation,
# canvas configuration, queue writes and submissions run in the normal pump.
clock="""{
  const raf=requestAnimationFrame;
  window.requestAnimationFrame=fn=>{
    if(fn.name!=="pump") return raf(fn);
    window.pumpFrame=fn;
    return 0;
  };
  const request=GPUAdapter.prototype.requestDevice;
  GPUAdapter.prototype.requestDevice=async function(){
    window.device=await request.call(this,{requiredFeatures:this.features.has("timestamp-query")?["timestamp-query"]:[]});
    return device;
  };
}"""
run="""async ([n,step,reuse])=>{
  document.querySelectorAll("button")[[1,10,50].indexOf(n)].click();
  document.querySelector("canvas").dispatchEvent(new PointerEvent("pointermove",{clientX:480+30*Math.max(0,step-7)}));
  timer.reset();
  const start=performance.now();
  pumpFrame(100*Math.min(7,step)+1);
  const submitted=performance.now();
  await device.queue.onSubmittedWorkDone();
  const result=await timer.read(reuse && step>7,0,submitted-start,performance.now()-start);
  return [timer.writes(),...result];
}"""

handler=partial(SimpleHTTPRequestHandler,directory=str(out/"web"))
server=ThreadingHTTPServer(("127.0.0.1",0),handler)
Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path="/usr/bin/chromium",args=[
        "--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader",
        "--use-angle=vulkan","--enable-unsafe-swiftshader"])
    pages=[]
    errors=[]
    for query in ("?full",""):
        page=browser.new_page(viewport={"width":960,"height":540})
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.add_init_script(clock)
        page.goto(f"http://127.0.0.1:{server.server_port}/{query}")
        page.wait_for_function("!!window.pumpFrame")
        print(browser.version,page.locator("footer").inner_text())
        page.add_style_tag(content="header,footer,nav{visibility:hidden}")
        page.evaluate('async()=>{window.timer=(await import("./dense.js")).instrument(device)}')
        pages.append(page)
    peak=0
    for n in (1,10,50):
        for step in range(15):
            frames=[]
            for side in range(2):
                use=side^(step&1)
                page=pages[use]
                page.bring_to_front()
                writes,b,_,upload,encode,total,*ticks=page.evaluate(run,[n,step,use])
                expected=64 if use and step>7 else 528*n+(0 if use and step else 176)
                assert b==expected and writes==(1 if use and step else 3),(n,step,use,b,writes)
                rows.append(("web",n,step,use,b,upload+encode,total,*ticks))
                frames.append(Image.open(BytesIO(page.screenshot())).convert("RGB"))
            assert not ImageChops.difference(*frames).getbbox(),(n,step)
            native=Image.frombytes("RGBA",(960,540),(out/f"reuse-{n}-{step}.rgba").read_bytes()).convert("RGB")
            delta=max(hi for _,hi in ImageChops.difference(native,frames[0]).getextrema())
            assert delta<=1,(n,step,delta)
            peak=max(peak,delta)
    print("45 paired frames per host, peak cross-host difference",peak)
    # Repeated tick, simultaneous camera and pose change, resize, partial
    # list and shadow change. All changes here require a full submission.
    page=pages[1]
    repeat="""async ms=>{
      timer.reset();
      pumpFrame(ms);
      await device.queue.onSubmittedWorkDone();
      return timer.writes();
    }"""
    assert page.evaluate(repeat,701)==0
    page.mouse.move(480,200)
    assert page.evaluate(repeat,801)==3
    page.set_viewport_size({"width":900,"height":540})
    assert page.evaluate(repeat,801)==3
    for _ in range(3):
        page.keyboard.press("ArrowRight")
    assert page.evaluate(repeat,801)==3
    assert page.evaluate(repeat,901)==3
    page.keyboard.press("Home")
    assert page.evaluate(repeat,901)==3
    page.keyboard.press("s")
    assert page.evaluate(repeat,901)==3
    for page in pages:
        page.evaluate("timer.close()")
        page.close()
    assert not errors,errors
    browser.close()
server.shutdown()

for row in rows[90:]:
    print("sample",*row)
for host in ("native","web"):
    for n in (1,10,50):
        for label,steps in (("pose",range(2,8)),("camera",range(9,15))):
            for use in (0,1):
                group=[r[4:] for r in rows if r[0]==host and r[1]==n and r[2] in steps and r[3]==use]
                assert len(group)==6
                print("median",host,n,label,use,*(round(median(s),3) for s in zip(*group)))
