"""Play Volley in Chromium: mouse, serve, sound, resize, pause, pixels, and the same match as the native test."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from threading import Thread
import os

from PIL import Image
from playwright.sync_api import sync_playwright

out = Path(__file__).resolve().parents[2] / "target/volley"
DATA = "document.querySelector('canvas').dataset"
# The test "the browser gives the same match" in tests.blood has the same number.
DIGEST = 386339338


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


with ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(out / "web"))) as server, \
        sync_playwright() as p:
    Thread(target=server.serve_forever, daemon=True).start()
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"), args=[
        "--enable-unsafe-webgpu", "--enable-features=Vulkan,WebGPU", "--use-webgpu-adapter=swiftshader",
        "--use-vulkan=swiftshader", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
        "--ignore-gpu-blocklist"])
    errors = []
    try:
        page = browser.new_page(viewport={"width": 480, "height": 300})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.add_init_script("""{
            const start = AudioBufferSourceNode.prototype.start;
            window.cues = 0;
            AudioBufferSourceNode.prototype.start = function(...args) { window.cues++; return start.apply(this, args); };
        }""")
        page.goto(f"http://127.0.0.1:{server.server_port}/?seed=5")
        page.wait_for_function(DATA + ".tick > 10 || document.querySelector('#message').textContent.startsWith('Volley stopped')")
        assert not errors, errors
        digest = page.evaluate("""async () => {
            const {instance} = await WebAssembly.instantiateStreaming(fetch("./volley.wasm"));
            const app = instance.exports;
            app.__wasm_call_ctors?.();
            const game = app.volley_open(3, 2, 1);
            while (app.volley_status(game, 7) < 6000 && app.volley_status(game, 3) < 3) app.volley_advance(game, 0.05);
            return app.volley_status(game, 8) >>> 0;
        }""")
        assert digest == DIGEST, ("the browser and native builds play different matches", digest)
        shot = Image.open(BytesIO(page.screenshot())).convert("RGB")
        raw = shot.crop((100, 60, 380, 200)).tobytes()
        assert sum(b > 150 and b > r + 60 for r, b in zip(raw[::3], raw[2::3])) > 200, ("no paddle in the picture", errors)

        page.mouse.move(330, 90)
        page.mouse.click(330, 90)
        page.wait_for_function(DATA + ".phase === '1'")
        page.wait_for_function(DATA + ".phase !== '1'", timeout=40000)
        assert page.evaluate(f"+{DATA}.mine + +{DATA}.its") == 1
        assert page.evaluate("window.cues") > 1, "no sound was scheduled"
        page.set_viewport_size({"width": 300, "height": 520})
        page.wait_for_timeout(500)
        assert page.evaluate("[document.querySelector('canvas').width, document.querySelector('canvas').height]") == [300, 520]
        page.click("#sound")
        assert page.text_content("#sound") == "Sound off"
        page.evaluate("document.querySelector('#sound').focus()")
        page.wait_for_timeout(300)
        tick = page.evaluate(DATA + ".tick")
        page.wait_for_timeout(300)
        assert page.evaluate(DATA + ".tick") == tick, "the game must stop without focus"
        page.close()

        page = browser.new_page(viewport={"width": 1000, "height": 625}, device_scale_factor=1)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{server.server_port}/?seed=3&demo")
        page.wait_for_function(f"{DATA}.rally >= 2", timeout=40000)
        page.screenshot(path=out / "court.png")
        # An odd height has a row of pixels that look straight ahead.
        shot = Image.open(out / "court.png").convert("L")
        rows = [sum(shot.crop((0, y, 300, y + 1)).tobytes()) for y in (308, 312, 316)]
        assert rows[1] > 0.6*min(rows[0], rows[2]), ("a dark line in the middle", rows)
        assert not errors, errors
        print(browser.version, "drawing, mouse, serve, sound, resize, pause and the native match passed")
    finally:
        browser.close()
        server.shutdown()
