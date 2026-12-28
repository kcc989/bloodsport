"""Opt-in SwiftShader draw and repeatability check after build.sh."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
import subprocess
import tempfile

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

out = Path(__file__).resolve().parents[2] / "target/skin"
handler = partial(SimpleHTTPRequestHandler, directory=str(out / "web"))
with ThreadingHTTPServer(("127.0.0.1", 0), handler) as http, sync_playwright() as p:
    Thread(target=http.serve_forever, daemon=True).start()
    browser = p.chromium.launch(executable_path="/usr/bin/chromium", args=[
        "--enable-unsafe-webgpu", "--enable-features=Vulkan",
        "--use-vulkan=swiftshader", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
    ])
    page = browser.new_page(viewport={"width": 900, "height": 620})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: print(message.text))
    page.goto(f"http://127.0.0.1:{http.server_port}/")
    page.wait_for_function("document.querySelector('output').textContent !== 'Loading'")
    assert not page.locator("input").is_disabled(), page.locator("output").inner_text()
    shots = []
    for name, time in [("bend",1), ("rest",0), ("reverse",3), ("replay",1)]:
        page.locator("input").fill(str(time))
        page.wait_for_function("s => document.querySelector('output').textContent === s",
                               arg=f"{time:.2f} s", timeout=12000)
        page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done(1))))")
        page.screenshot(path=out / f"{name}.png")
        page.locator("canvas").screenshot(path=out / "canvas.png")
        image = Image.open(out / "canvas.png").convert("RGB")
        green = sum(g > 100 and g > 1.5*r for r,g,b in image.get_flattened_data())
        assert green > 5000, green
        shots.append(image)
    for other in shots[1:3]:
        changed = sum(max(rgb)>20 for rgb in ImageChops.difference(shots[0],other).get_flattened_data())
        assert changed > 20000, changed
    assert ImageChops.difference(shots[0],shots[3]).getbbox() is None
    print(browser.version, page.locator("footer").inner_text(), "3 poses, exact replay")
    with tempfile.TemporaryDirectory() as temp:
        reference = Path(temp) / "native.bin"
        subprocess.run(["./check", str(reference)], cwd=out, check=True,
                       env={**os.environ, "LD_LIBRARY_PATH": str(out)})
        page.route("**/native.bin", lambda route: route.fulfill(path=reference))
        print(page.evaluate("async () => (await import('./parity.js')).comparePalettes('./native.bin')"))
    assert not errors, errors
    browser.close()
    http.shutdown()
