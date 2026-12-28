"""Opt-in software WebGPU integration check. Run after build.sh."""
from base64 import b64decode
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from threading import Thread
from time import monotonic
import os

from PIL import Image
from playwright.sync_api import sync_playwright


def triangle(page, low, high):
    deadline = monotonic() + 10
    while monotonic() < deadline:
        data = page.locator("canvas").evaluate("el => el.toDataURL().split(',')[1]")
        with Image.open(BytesIO(b64decode(data))) as image:
            w, h = image.size
            rows = [y for y in range(h) if image.getpixel((w // 2, y))[1] > 105]
            if rows and low < (rows[0] + rows[-1]) / (2 * h) < high:
                print("Triangle bounds", rows[0], rows[-1], "on", w, h)
                return w, h
    raise AssertionError(page.locator("output").inner_text())


def verify(page):
    canvas = page.locator("canvas")
    output = page.locator("output")
    page.wait_for_function("() => +document.querySelector('output').dataset.tick > 60")
    size = triangle(page, .78, .88)
    for _ in range(2):
        page.evaluate("dispatchEvent(new PageTransitionEvent('pagehide',{persisted:true}))")
        page.get_by_text("Paused", exact=True).wait_for()
        tick = int(output.get_attribute("data-tick"))
        page.keyboard.press("Space")
        page.evaluate("dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true}))")
        page.wait_for_function("n => +document.querySelector('output').dataset.tick > n", arg=tick)
        triangle(page, .78, .88)
    page.keyboard.press("Space")
    triangle(page, .08, .44)
    page.locator("h1").click()
    page.get_by_text("Paused", exact=True).wait_for()
    tick = output.get_attribute("data-tick")
    page.wait_for_function("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve(true))))")
    assert output.get_attribute("data-tick") == tick
    page.set_viewport_size({"width": 500, "height": 600})
    page.wait_for_function("() => document.querySelector('canvas').width === 450")
    assert output.get_attribute("data-tick") == tick
    canvas.focus()
    page.wait_for_function("n => +document.querySelector('output').dataset.tick >= n", arg=int(tick) + 110)
    assert size != triangle(page, .78, .88)
    canvas.tap()
    triangle(page, .08, .44)
    page.get_by_role("button").click()
    page.get_by_text("Stopped", exact=True).wait_for()
    tick = output.get_attribute("data-tick")
    canvas.click()
    page.keyboard.press("Space")
    assert output.get_attribute("data-tick") == tick
    assert output.inner_text() == "Stopped"


web = Path(__file__).resolve().parents[2] / "target/interactive-platform/web"
handler = partial(SimpleHTTPRequestHandler, directory=str(web))
with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
                args=["--enable-unsafe-webgpu", "--enable-features=Vulkan",
                      "--use-vulkan=swiftshader", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
            page = browser.new_page(viewport={"width": 800, "height": 600}, has_touch=True)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            try:
                verify(page)
                # Obtain the actual software device without adding a public test API.
                page.add_init_script("""const request = GPUAdapter.prototype.requestDevice;
                    GPUAdapter.prototype.requestDevice = async function(...args) {
                        return window.testGPU = await request.apply(this, args);
                    };""")
                page.reload()
                page.wait_for_function("() => +document.querySelector('output').dataset.tick > 10")
                page.evaluate("testGPU.destroy()")
                page.get_by_text("GPU device lost (destroyed). Reload to restart.", exact=True).wait_for()
                assert page.get_by_role("button").is_disabled()
                assert len(errors) == 1 and "GPU device lost (destroyed)" in errors[0], errors
                errors.clear()
                page.reload()
                page.wait_for_function("() => +document.querySelector('output').dataset.tick > 10")
                page.evaluate("dispatchEvent(new PageTransitionEvent('pagehide'))")
                page.get_by_text("Stopped", exact=True).wait_for()
            finally:
                print(page.locator("output").inner_text(), errors)
                browser.close()
            assert not errors, errors
    finally:
        server.shutdown()
