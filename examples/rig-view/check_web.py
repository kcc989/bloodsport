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
        if mesh=="morph" and "--compare" in sys.argv and name!="flat":
            import numpy as np
            with page.expect_download() as event:
                page.keyboard.press("v")
            xyz=np.fromfile(event.value.path(),"<f4").reshape(-1,4)[:,:3]
            expected=np.fromfile(out/f"reference-{x//8}.bin","<f4").reshape(-1,3)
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
    for n in (1, 10, 50):
        page.get_by_role("button", name=str(n), exact=True).click()
        page.wait_for_timeout(550)
        page.screenshot(path=out / f"{n}.png")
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
    assert not errors, errors
    browser.close()
server.shutdown()
