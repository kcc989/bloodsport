"""Run the native stream consumer, then draw its decoded output on loopback."""
from pathlib import Path
import os

mesh = Path("mesh.bmas").read_bytes()
Path("truncated").write_bytes(mesh[:-1])
Path("oversize").write_bytes(mesh+b"x")
Path("damaged").write_bytes(mesh[:-1]+bytes([mesh[-1]^1]))
# Spawn without a forked Python heap and measure only this Linux child.
pid = os.posix_spawn("../sample", ["../sample"], os.environ)
_, status, usage = os.wait4(pid, 0)
assert os.waitstatus_to_exitcode(status) == 0, status
print("native child peak RSS KiB", usage.ru_maxrss)

from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from threading import Thread
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

Path("index.html").write_text('<input type=file multiple hidden><canvas></canvas>')
with ThreadingHTTPServer(("127.0.0.1", 0), SimpleHTTPRequestHandler) as http, sync_playwright() as p:
    Thread(target=http.serve_forever, daemon=True).start()
    browser = p.chromium.launch(executable_path="/usr/bin/chromium", args=[
        "--enable-unsafe-webgpu", "--enable-features=Vulkan",
        "--use-vulkan=swiftshader", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
    ])
    page = browser.new_page()
    page.goto(f"http://127.0.0.1:{http.server_port}/")
    page.locator("input").set_input_files(["manifest.json","mesh.bmas","clip.bmas",
                                          "material.json","texture.bmas"])
    print(browser.version,page.evaluate("""async () => (await import('./draw.js')).prepare(
        document.querySelector('input').files,document.querySelector('canvas'))"""))
    shots = []
    for pose in (0,1,0):
        page.evaluate("i => draw(i)",pose)
        shot = Image.open(BytesIO(page.locator("canvas").screenshot())).convert("RGB")
        assert sum(g > 100 and g > 1.5*r for r,g,b in shot.get_flattened_data()) > 5000
        shots.append(shot)
    changed = sum(max(rgb)>20 for rgb in ImageChops.difference(*shots[:2]).get_flattened_data())
    assert changed > 20000 and ImageChops.difference(shots[0],shots[2]).getbbox() is None
    print("changed pixels",changed,"exact replay")
    page.evaluate("release()")
    browser.close()
    http.shutdown()
