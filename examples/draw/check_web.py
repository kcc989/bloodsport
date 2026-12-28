"""Opt-in, localhost-only SwiftShader proof. Run after build.sh."""
from base64 import b64decode
from io import BytesIO
from time import monotonic
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from PIL import Image
from playwright.sync_api import sync_playwright

out = Path(__file__).resolve().parents[2] / "target/draw"
handler = partial(SimpleHTTPRequestHandler, directory=str(out / "web"))
server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
Thread(target=server.serve_forever, daemon=True).start()


def capture(page, name, x):
    # Poll actual WebGPU canvas pixels, independent of the headless compositor.
    deadline = monotonic() + 12
    while monotonic() < deadline:
        data = page.locator("canvas").evaluate("el => el.toDataURL().split(',')[1]")
        pixels = b64decode(data)
        with Image.open(BytesIO(pixels)) as image:
            if image.size != (640, 400) or image.getpixel((x, 200))[1] <= 100:
                continue
            assert image.getpixel((480 - x, 200)) == image.getpixel((0, 0))
            (out / f"{name}.png").write_bytes(pixels)
            screenshot = out / f"{name}-page.png"
            page.screenshot(path=screenshot)
            with Image.open(screenshot) as visible:
                assert visible.getpixel((x, 200))[1] > 100
                assert visible.getpixel((480 - x, 200)) == visible.getpixel((0, 0))
            return
    raise AssertionError(page.locator("small").inner_text())


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=[
        "--enable-unsafe-webgpu", "--enable-features=Vulkan",
        "--use-vulkan=swiftshader", "--use-angle=vulkan", "--enable-unsafe-swiftshader",
    ])
    page = browser.new_page(viewport={"width": 640, "height": 400})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    capture(page, "center", 320)
    page.mouse.move(160, 200)
    capture(page, "moved", 160)
    print(browser.version, page.locator("small").inner_text())
    page.set_viewport_size({"width": 512, "height": 320})
    page.wait_for_function("document.querySelector('canvas').width === 512")
    page.evaluate("""async () => {
        const {triangleTarget} = await import('./triangle.js');
        const device = await (await navigator.gpu.requestAdapter()).requestDevice();
        const code = await (await fetch('./geometry.wgsl.inc')).text();
        const pass = await triangleTarget(document.createElement('canvas'), device, code);
        const bytes = new Uint8Array(64);
        if (pass.submit(0, 10, bytes)) throw Error('submitted empty target');
        let rejected = false;
        try { pass.submit(10, 10, bytes.subarray(1)); }
        catch (e) { rejected = e instanceof RangeError; }
        if (!rejected) throw Error('accepted short record');
        pass.close();
        pass.close();
        device.destroy();
        try { pass.submit(10, 10, bytes); }
        catch (e) { if (e.message === 'Target closed') return; }
        throw Error('accepted closed target');
    }""")
    assert not errors, errors
    browser.close()
server.shutdown()
