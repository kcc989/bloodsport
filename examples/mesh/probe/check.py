"""Drive the visible collider lab and compare with native RGBA results."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

out = Path(__file__).resolve().parents[3] / "target/probe"
server = ThreadingHTTPServer(("127.0.0.1",0), partial(SimpleHTTPRequestHandler,directory=str(out/"web")))
Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/chromium", args=[
        "--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader",
        "--use-angle=vulkan","--enable-unsafe-swiftshader"])
    page = browser.new_page(viewport={"width":960,"height":640})
    page.on("console",lambda m:print(m.text[:240]))
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    status=page.locator("output")
    def wait(text):
        page.wait_for_function("value=>document.querySelector('output').textContent.includes(value)",arg=text,timeout=15000)
    def snap(name):
        page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))")
        page.screenshot(path=out/f"{name}.png")
        print(name,status.inner_text())
    wait("Tick 0")
    snap("start")
    page.mouse.click(480,320)
    wait("Pick 3")
    snap("pick")
    for i in range(1,9):
        page.locator("#step").click()
        wait(f"Tick {i} ")
    snap("motion")
    page.locator("#wire").click()
    wait("0 segments")
    snap("solid")
    page.locator("#fx").click()
    snap("bypass")
    page.keyboard.press("ArrowRight")
    snap("plain")
    with page.expect_download() as event:
        page.locator("#save").click()
    event.value.save_as(out/"web.rgba")
    page.locator("#play").click()
    page.wait_for_function("parseInt(document.querySelector('output').textContent.split(' ')[1])>60")
    page.locator("#reset").click()
    wait("Tick 0")
    page.mouse.click(80,100)
    snap("miss")
    page.set_viewport_size({"width":751,"height":515})
    page.wait_for_function("document.querySelector('canvas').width===751")
    with page.expect_download() as event:
        page.locator("#save").click()
    assert len(event.value.path().read_bytes())==751*515*4
    page.evaluate("""async () => {
        const {postTarget}=await import("./post.js");
        const device=await (await navigator.gpu.requestAdapter()).requestDevice();
        device.pushErrorScope("validation");
        const code=await (await fetch("edges.wgsl")).text();
        const target=await postTarget(device,"rgba8unorm",code,["plain","contour"]);
        const require=value=>{if (!value) throw Error("Lifetime failure")};
        async function rejects(fn) {
            try {await fn();} catch {return;}
            throw Error("Expected rejection");
        }
        require(target.resize(65,2));
        const view=target.view;
        require(!target.resize(0,2) && target.resize(65,2) && target.view===view);
        await rejects(()=>target.encode(device.createCommandEncoder(),view));
        await rejects(()=>target.read(1023));
        const reading=target.read(1024);
        await rejects(()=>target.read(1024));
        require(target.resize(7,3) && view!==target.view);
        require((await reading).rgba.length===520);
        target.close();
        target.close();
        await rejects(()=>target.resize(7,3));
        await rejects(()=>target.read(1024));
        require(!(await device.popErrorScope()));
        device.destroy();
    }""")
    assert not errors,errors
    browser.close()
server.shutdown()

assert (out/"plain.rgba").read_bytes()==(out/"web.rgba").read_bytes()==(out/"raw.rgba").read_bytes()
previous=None
for name in ("start","pick","motion","solid","bypass","plain","miss"):
    image=Image.open(out/f"{name}.png").convert("RGB")
    native=Image.frombytes("RGBA",image.size,(out/f"{name}.rgba").read_bytes()).convert("RGB")
    region=(0,72,960,580)
    shown=image.crop(region)
    assert not ImageChops.difference(shown,native.crop(region)).getbbox(),name
    if previous:
        diff=ImageChops.difference(shown,previous)
        red,green,blue=diff.split()
        changed=diff.width*diff.height-ImageChops.lighter(red,ImageChops.lighter(green,blue)).histogram()[0]
        print(name,"changed pixels",changed)
        assert changed>300
    previous=shown
