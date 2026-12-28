"""Compare native sampled records with both compute palette layouts."""
from pathlib import Path
from io import BytesIO
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

source = Path(__file__).resolve().parents[2] / "skin"
names = ["man", "figure", "transfer", "fox0", "fox1", "fox2", "tree10", "tree923"]
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/chromium", args=[
        "--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
        "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
    ])
    page = browser.new_page()
    base = "http://127.0.0.1/"
    page.route("**/*", lambda route: route.abort())
    page.route(base, lambda route: route.fulfill(body="<html></html>", content_type="text/html"))
    for name in names:
        page.route(base+name+".bin", lambda route: route.fulfill(path=Path(route.request.url.split("/")[-1])))
    for name in ("parity.js", "parity.wgsl"):
        page.route(base+name, lambda route: route.fulfill(path=source/route.request.url.split("/")[-1]))
    graphics = source.parents[1] / "backends/gfx-web"
    for name in ("mesh.js", "mesh.wgsl"):
        page.route(base+name,lambda route: route.fulfill(path=graphics/route.request.url.split("/")[-1]))
    page.route(base+"indices.bin",lambda route: route.fulfill(path=Path("indices.bin")))
    page.goto(base)
    print(browser.version, page.evaluate("async names => (await import('./parity.js')).compareRecords(names)", names))
    # Draw the native packed reference buffers after compute parity checks.
    page.evaluate("""async () => {
      const {meshTarget} = await import('./mesh.js');
      const code = await (await fetch('mesh.wgsl')).text();
      const device = await (await navigator.gpu.requestAdapter()).requestDevice();
      const canvas = document.body.appendChild(document.createElement('canvas'));
      const data = await (await fetch('transfer.bin')).arrayBuffer();
      const [n,joints,frames] = new Uint32Array(data,0,3);
      const poses = new Float32Array(data,12+n*64+frames*joints*(64+48));
      if (poses.length !== n*8*frames) throw Error('unexpected frame layout');
      const indices = new Uint32Array(await (await fetch('indices.bin')).arrayBuffer());
      const material = {width:1,height:1,tint:new Float32Array([1,1,1,1])};
      const rgba = new Uint8Array([240,165,52,255]);
      const targets = [];
      for (const i of [0,frames-1]) {
        const vertices = poses.subarray(i*n*8,(i+1)*n*8);
        targets.push(await meshTarget(canvas,device,code,{vertices,indices,material,rgba}));
      }
      const camera = new Float32Array([1,0,0,2, 0,1,0,2, 0,0,-1,0.1, 0,0.75,2.3,30]);
      window.showPose = async i => {
        if (!targets[i].submit(512,512,camera)) throw Error('submit');
        await device.queue.onSubmittedWorkDone();
      };
      window.release = () => { targets.forEach(t => t.close()); device.destroy(); };
    }""")
    shots = []
    for i in [0,1,0]:
        page.evaluate("i => showPose(i)",i)
        shot = Image.open(BytesIO(page.locator("canvas").screenshot())).convert("RGB")
        coverage = sum(r > b*2 for r,g,b in shot.get_flattened_data())
        assert coverage > 3000, coverage
        shots.append(shot)
    changed = sum(max(rgb)>20 for rgb in ImageChops.difference(*shots[:2]).get_flattened_data())
    assert changed > 1000 and ImageChops.difference(shots[0],shots[2]).getbbox() is None, changed
    print("retarget indexed draw", changed, "changed pixels, exact replay")
    page.evaluate("release()")
    browser.close()
