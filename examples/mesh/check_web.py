"""Opt-in, localhost-only SwiftShader proof. Run after build.sh."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from PIL import Image
from playwright.sync_api import sync_playwright

out = Path(__file__).resolve().parents[2] / "target/mesh"
handler = partial(SimpleHTTPRequestHandler, directory=str(out / "web"))
server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
Thread(target=server.serve_forever, daemon=True).start()

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=[
        "--enable-unsafe-webgpu", "--enable-features=Vulkan",
        "--use-vulkan=swiftshader", "--use-angle=vulkan", "--enable-unsafe-swiftshader",
    ])
    page = browser.new_page(viewport={"width": 800, "height": 540})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    page.wait_for_function("document.querySelector('footer').innerText.includes('WebGPU /')")
    print(browser.version, page.locator("footer").inner_text())
    for name, point in [("orbit", None), ("front", (400, 270)), ("left", (50, 140))]:
        if point:
            page.mouse.move(*point)
        page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done(1))))")
        page.screenshot(path=out / f"{name}.png")
        with Image.open(out / f"{name}.png") as image:
            assert image.size == (800, 540)
            # The front face was submitted first. The back face, submitted
            # last, would obscure the warm tile at (360, 230) without depth.
            if name == "front":
                r, g, b = image.getpixel((360, 230))[:3]
                assert r > 170 and r > g > b, (r, g, b)
                assert image.getpixel((425, 230))[1] > 160
                assert image.getpixel((240, 240)) == image.getpixel((0, 0))
            else:
                assert image.getpixel((250, 220)) != image.getpixel((0, 0))
                assert image.getpixel((480, 260))[1] > 50
    page.set_viewport_size({"width": 640, "height": 400})
    page.wait_for_function("document.querySelector('canvas').width === 640")
    page.screenshot(path=out / "resize.png")
    with Image.open(out / "resize.png") as image:
        assert image.getpixel((300, 180)) != image.getpixel((0, 0))
    print("Frame interval ms (includes scheduling)", page.evaluate("""async () => {
        const times = [];
        for (let i = 0; i < 111; ++i) times.push(await new Promise(requestAnimationFrame));
        const dt = times.slice(11).map((v, i) => v - times[i + 10]).sort((a, b) => a - b);
        return [dt[49], dt[94], dt[98]];
    }"""))
    assert "WebGPU /" in page.locator("footer").inner_text()
    page.evaluate("""async () => {
        const {meshTarget} = await import('./mesh.js');
        const device = await (await navigator.gpu.requestAdapter()).requestDevice();
        const code = await (await fetch('./mesh.wgsl')).text();
        const input = {
            vertices: new Float32Array(24), indices: new Uint32Array([0, 1, 3]),
            material: {width: 1, height: 1, tint: new Float32Array(4)},
            rgba: new Uint8Array(4),
        };
        const open = () => meshTarget(document.createElement('canvas'), device, code, input);
        const reject = async (f, type) => {
            try { await f(); } catch (e) { if (e instanceof type) return; throw e; }
            throw Error('unexpected acceptance');
        };
        await reject(open, RangeError);
        input.indices[2] = 2;
        input.material.width = 2;
        await reject(open, RangeError);
        input.material.width = 1;
        const target = await open();
        const view = new Float32Array(16);
        await reject(() => target.submit(4, 4, view), RangeError);
        view[11] = 0.1;
        view[15] = 20;
        if (target.submit(0, 4, view)) throw Error('zero size accepted');
        target.close();
        target.close();
        await reject(() => target.submit(4, 4, view), Error);
        device.destroy();
    }""")
    assert not errors, errors
    browser.close()
server.shutdown()
