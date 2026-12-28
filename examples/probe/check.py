"""Compare native frame buffers with actual browser input and canvas output."""
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import math
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright

out = Path(__file__).resolve().parents[2] / "target/probe"
native = c.CDLL(str(out / "libprobe.so"))
assert native.probe_abi() >> 16 == 1
native.probe_frame.argtypes = [c.POINTER(c.c_float), c.c_size_t, c.c_int32, c.c_int32, c.c_int32, c.c_float]
native.probe_frame.restype = c.c_uint32
packet = (c.c_float * 18)()
assert native.probe_frame(packet, 17, 3, 320, 240, 0) == 0


def compare(canvas, expected):
    frame = canvas.evaluate("el => JSON.parse(el.dataset.frame)")
    assert frame["hit"] == expected, frame
    assert native.probe_frame(packet, 18, 3, frame["x"], frame["y"], frame["yaw"]) == expected
    for a, b in zip(packet, frame["p"], strict=True):
        assert math.isclose(a, b, abs_tol=0.0002), (a, b)
    return frame


handler = partial(SimpleHTTPRequestHandler, directory=out / "web")
with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
    Thread(target=server.serve_forever, daemon=True).start()
    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
    page = browser.new_page(viewport={"width": 900, "height": 740})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    canvas = page.locator("canvas[data-frame]")
    canvas.wait_for(timeout=10000)
    initial = compare(canvas, 2)
    assert canvas.evaluate("""el => {
      const p=el.getContext('2d').getImageData(0,0,640,480).data;
      let count=0;
      for(let i=0;i<p.length;i+=4) if(p[i+1]>210 && p[i+2]>170 && p[i+3]>180) count++;
      return count;
    }""") > 500
    page.screenshot(path=out / "probe.png")
    canvas.hover(position={"x": 8, "y": 8})
    compare(canvas, 1)
    canvas.hover()
    page.mouse.down()
    box = canvas.bounding_box()
    page.mouse.move(box["x"]+370, box["y"]+240, steps=5)
    page.mouse.up()
    assert compare(canvas, 2)["p"] != initial["p"]
    canvas.press("ArrowLeft")
    compare(canvas, 2)
    page.get_by_role("button", name="Reset").click()
    assert compare(canvas, 2) == initial
    page.set_viewport_size({"width": 360, "height": 640})
    canvas.hover()
    compare(canvas, 2)
    assert not errors, errors
    print(browser.version, "six native/WASM packets and canvas pixels passed")
    browser.close()
    server.shutdown()
