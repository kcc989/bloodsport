"""End-to-end input, mission state, audio sources and rendered frame checks."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
import sys

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

out = Path(__file__).resolve().parents[2] / "target/relay"
handler = partial(SimpleHTTPRequestHandler, directory=str(out / "web"))
with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as p:
    Thread(target=server.serve_forever, daemon=True).start()
    # Linux renders in software. Chrome on a Mac has no Vulkan, so it uses the real GPU.
    args = [] if sys.platform == "darwin" else [
        "--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
        "--use-angle=vulkan", "--enable-unsafe-swiftshader"]
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"), args=args)
    try:
        page = browser.new_page(viewport={"width": 1000, "height": 760})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda msg: print(msg.text[:220]) if msg.type == "error" else None)
        page.add_init_script("""{
            const start = AudioBufferSourceNode.prototype.start;
            window.cues = 0;
            AudioBufferSourceNode.prototype.start = function(...args) {
                const r = start.apply(this, args); window.cues++; return r;
            };
        }""")
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        page.wait_for_function("document.querySelector('output').textContent !== 'Preparing route…'")
        assert page.text_content("output") == "Ready", (page.text_content("output"), errors)
        page.wait_for_timeout(400)
        page.screenshot(path=out / "ready.png")
        page.click("#sound")
        page.wait_for_function("window.cues === 1")
        page.keyboard.press("Space")
        page.wait_for_function("+document.querySelector('canvas').dataset.tick > 10")
        page.keyboard.press("j")
        page.wait_for_function("document.querySelector('canvas').dataset.jumps === '1'")
        page.keyboard.press("Space")
        assert page.text_content("output") == "Paused"
        tick = page.get_attribute("canvas", "data-tick")
        page.wait_for_timeout(160)
        assert page.get_attribute("canvas", "data-tick") == tick
        page.click("#run")
        page.get_by_text("Jump to cross", exact=True).wait_for(timeout=20000)
        gate = page.get_attribute("canvas","data-tick")
        page.wait_for_timeout(200)
        assert gate == page.get_attribute("canvas","data-tick")
        page.screenshot(path=out / "gate.png")
        page.click("#jump")
        page.get_by_text("Delivered", exact=True).wait_for(timeout=20000)
        assert page.evaluate("window.cues") >= 4
        page.wait_for_timeout(300)
        page.screenshot(path=out / "delivered.png")
        with Image.open(out / "ready.png") as a, Image.open(out / "delivered.png") as b:
            bounds = ImageChops.difference(a.convert("RGB"), b.convert("RGB")).crop((0,200,1000,510)).getbbox()
            assert bounds and bounds[2]-bounds[0] > 350, bounds
        page.click("#reset")
        assert page.text_content("output") == "Ready"
        assert page.get_attribute("canvas", "data-tick") == "0"
        page.set_viewport_size({"width":390, "height":780})
        page.wait_for_timeout(300)
        page.screenshot(path=out / "mobile.png")
        # Move to other display scales, then start again on a dense display.
        session = page.context.new_cdp_session(page)
        for scale, ratio in ((2, 2), (4, 3), (1, 1), (2, 2)):
            session.send("Emulation.setDeviceMetricsOverride",
                         {"width": 390, "height": 780, "deviceScaleFactor": scale, "mobile": False})
            if scale == 2:
                page.reload()
                page.wait_for_function("document.querySelector('output').textContent !== 'Preparing route…'")
            page.wait_for_timeout(500)
            size, expected = page.evaluate("""ratio => {
                const c = document.querySelector("canvas");
                return [[c.width, c.height], [c.clientWidth, c.clientHeight].map(x => Math.round(x*ratio))];
            }""", ratio)
            assert size == expected, (scale, size, expected)
            assert page.text_content("output") == "Ready", (page.text_content("output"), errors)
        page.screenshot(path=out / "dense.png")
        page.evaluate("window.dispatchEvent(new Event('pagehide'))")
        assert page.text_content("output") == "Closed"
        assert not errors, errors
        print(browser.version, "route, jump, pause, audio, arrival, reset and cleanup passed")
    finally:
        browser.close()
        server.shutdown()
