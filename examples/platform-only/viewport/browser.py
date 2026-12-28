if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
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


def regions(page, ratio):
    page.goto(url+"/regions.html")
    first, second = (
        page.locator("canvas").nth(0), page.locator("canvas").nth(1))
    field = page.get_by_label("First", exact=True)
    second.evaluate("""c => c.addEventListener("pointerdown", e => window.pointer=e.pointerId, true)""")

    def color(x, y, rgb):
        page.wait_for_function("""([x,y,rgb])=>{
          const c=document.querySelector('canvas');
          return [...c.getContext('2d').getImageData(x,y,1,1).data].slice(0,3).join()===rgb
        }""", arg=[int(x*ratio), int(y*ratio), rgb])

    first.click(position={"x":160,"y":150})
    first.click(position={"x":80,"y":150}, modifiers=["Shift"])
    assert field.evaluate("f=>[f.selectionStart,f.selectionEnd,f.selectionDirection]")==[2,6,"backward"]
    color(80,150,"255,228,131")
    color(120,150,"72,174,160")
    first.evaluate("c=>c.style.height='360px'")
    color(80,180,"255,228,131")
    color(120,180,"72,174,160")
    color(80,150,"16,23,37")
    if ratio == 1:
        session = page.context.new_cdp_session(page)
        for ratio in (2, 1):
            session.send("Emulation.setDeviceMetricsOverride",
                         dict(width=1280,height=720,deviceScaleFactor=ratio,mobile=False))
            page.wait_for_function("w=>document.querySelector('canvas').width===w",arg=400*ratio)
            color(80,180,"255,228,131")
            color(120,180,"72,174,160")
        session.detach()
    page.keyboard.type("j")
    color(100,180,"255,228,131")
    color(120,180,"68,84,112")
    box = second.bounding_box()
    page.mouse.move(box["x"]+140, box["y"]+150)
    page.mouse.down()
    assert page.get_by_label("Second",exact=True).evaluate("f=>document.activeElement===f && f.selectionStart===5")
    assert not second.evaluate("c=>c.hasPointerCapture(window.pointer)")
    page.mouse.up()
    color(100,180,"68,84,112")
    first.click(position={"x":80,"y":20})
    assert not field.evaluate("f=>document.activeElement===f")
    first.evaluate("c=>c.parentNode.style.zoom='125%'")
    box = first.bounding_box()
    page.mouse.click(box["x"]+100,box["y"]+225)
    assert field.evaluate("f=>document.activeElement===f && f.selectionStart===2")
    color(80,180,"255,228,131")
    print("Browser selection and focus handoff passed", ratio)


with ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory="public")) as server:
    url = f"http://127.0.0.1:{server.server_port}"
    Thread(target=server.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        for scale in (1, 1.25, 2):
            tab = browser.new_page(device_scale_factor=scale)
            tab.set_default_timeout(4000)
            verify(tab, scale)
            regions(tab, scale)
            tab.close()
        tab = browser.new_page()
        tab.goto(url)
        rows = tab.evaluate(Path(__file__).with_name("delay.js").read_text())
        native = [list(map(int,row.split())) for row in Path("delayed.txt").read_text().splitlines()]
        assert rows == native and len(rows) == 514
        assert rows[0] == [9,160,150,400,300,64,128,-1]
        assert rows[-2] == [13,400,300,800,600,160,160,160]
        print("514 delayed pointer samples agreed across SDL and Chromium")
        tab.close()
        browser.close()
    server.shutdown()
