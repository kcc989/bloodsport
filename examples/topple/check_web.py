"""Play Topple in Chromium: keyboard, mouse, end of round, restart, sound and pixels."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from threading import Thread
import os

from PIL import Image
from playwright.sync_api import sync_playwright

out = Path(__file__).resolve().parents[2] / "target/topple"
PHASE = "document.querySelector('canvas').dataset.phase"
SCORE = "+document.querySelector('canvas').dataset.score"


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


with ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(out / "web"))) as server, \
        sync_playwright() as p:
    Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/?seed=7"
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"), args=[
        "--enable-unsafe-webgpu", "--enable-features=Vulkan,WebGPU", "--use-webgpu-adapter=swiftshader",
        "--use-vulkan=swiftshader", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
        "--ignore-gpu-blocklist"])
    errors = []

    def visit(suffix="", **options):
        page = browser.new_page(**options)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.add_init_script("""{
            const start = AudioBufferSourceNode.prototype.start;
            window.cues = 0;
            AudioBufferSourceNode.prototype.start = function(...args) {
                const r = start.apply(this, args); window.cues++; return r;
            };
        }""")
        page.goto(url + suffix)
        page.wait_for_function(PHASE + " === '0'")
        return page

    try:
        page = visit(viewport={"width": 1000, "height": 700})
        page.wait_for_timeout(300)
        shot = Image.open(BytesIO(page.screenshot(path=out / "ready.png"))).convert("RGB")
        raw = shot.crop((250, 150, 750, 600)).tobytes()
        warm = sum(r > 150 and r > b + 40 for r, b in zip(raw[::3], raw[2::3]))
        assert warm > 5000, ("no slabs in the picture", warm, errors)

        # Drop at the start of the swing each time, until a slab falls off.
        for _ in range(12):
            page.wait_for_function(PHASE + " !== '1'", timeout=20000)
            if page.evaluate(PHASE) == "2":
                break
            page.wait_for_timeout(650)
            page.keyboard.press("Space")
        page.wait_for_function(PHASE + " === '2'", timeout=20000)
        assert "It toppled" in page.text_content("#message")
        assert page.evaluate("window.cues") > 0, "no sound was scheduled"
        page.wait_for_timeout(1500)
        page.screenshot(path=out / "toppled.png")
        page.keyboard.press("Space")
        page.wait_for_function(PHASE + " === '0'")
        assert page.evaluate(SCORE) == 0
        page.mouse.click(500, 400)
        page.wait_for_function(PHASE + " === '1'")
        page.click("#sound")
        assert page.text_content("#sound") == "Sound off"
        page.close()

        page = visit("&demo", viewport={"width": 390, "height": 780}, device_scale_factor=2)
        page.wait_for_function(SCORE + " >= 12", timeout=45000)
        assert page.evaluate("document.querySelector('canvas').width") == 780
        page.screenshot(path=out / "tower.png")
        assert not errors, errors
        print(browser.version, "drawing, keyboard, mouse, topple, restart, sound and demo passed")
    finally:
        browser.close()
        server.shutdown()
