from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from threading import Thread

from playwright.sync_api import sync_playwright


def verify(page, ratio):
    page.goto(url)
    page.wait_for_function("document.querySelector('output').value === 'Click to focus'")
    page.mouse.click(60, 60)
    page.mouse.move(336, 256)
    page.wait_for_function("document.querySelector('output').value === '160, 90'")
    canvas = page.locator("canvas")
    assert canvas.evaluate("c => c.width") == 640 * ratio

    def pixel(x, y):
        return canvas.evaluate("""(c,[x,y]) =>
          [...c.getContext('2d').getImageData(x,y,1,1).data].slice(0,3)""", [x, y])

    edge = int(60 * ratio)
    assert pixel(25, edge-1) == [16, 23, 37]
    assert pixel(25, edge) == [72, 174, 160]
    assert pixel(int(320.5 * ratio), int(240.5 * ratio)) == [255, 228, 131]
    page.mouse.down()
    page.mouse.move(5, 180)
    page.wait_for_function("document.querySelector('output').value.startsWith('Move')")
    page.mouse.up()
    canvas.evaluate("c => Object.assign(c.style,{width:'720px',height:'270px'})")
    page.wait_for_function("w => document.querySelector('canvas').width === w", arg=720 * ratio)
    page.mouse.move(376, 151)
    page.wait_for_function("document.querySelector('output').value === '160, 90'")
    page.locator("button").click()
    page.wait_for_function("document.querySelector('output').value === 'Click to focus'")
    assert pixel(300, 100) == [68, 84, 112]
    if ratio == 1:
        session = page.context.new_cdp_session(page)
        for dpr in (2, 1):
            session.send("Emulation.setDeviceMetricsOverride",
                         dict(width=1280, height=720, deviceScaleFactor=dpr, mobile=False))
            page.wait_for_function("w => document.querySelector('canvas').width === w", arg=720*dpr)
            assert canvas.evaluate("c => c.clientWidth") == 720
            assert pixel(120*dpr-1, 100) == [16, 23, 37]
            assert pixel(120*dpr, 100) == [68, 84, 112]
        session.detach()
    print("Chromium viewport passed", ratio)


with ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory="public")) as server:
    url = f"http://127.0.0.1:{server.server_port}"
    Thread(target=server.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        for scale in (1, 1.25, 2):
            tab = browser.new_page(device_scale_factor=scale)
            tab.set_default_timeout(4000)
            verify(tab, scale)
            tab.close()
        browser.close()
    server.shutdown()
