"""Only run inside a dedicated 1024x768 Xvfb. Uses XTest on this display."""
import ctypes as c
import os
from pathlib import Path
import re
import subprocess
import time

from PIL import ImageGrab, ImageChops

display = os.environ["DISPLAY"]
if os.environ.get("ROUTE_XVFB") != display:
    raise SystemExit("Set ROUTE_XVFB to the dedicated Xvfb DISPLAY")
x = c.CDLL("libX11.so.6")
xt = c.CDLL("libXtst.so.6")
x.XOpenDisplay.restype = c.c_void_p
d = c.c_void_p(x.XOpenDisplay(None))
assert d


def find_window(title):
    listing = subprocess.check_output(["xwininfo", "-root", "-tree"], text=True)
    match = re.search(r'(0x[0-9a-f]+) "' + re.escape(title) + r'".*? (\d+)x(\d+)\+(\d+)\+(\d+)', listing)
    if match:
        return tuple(int(v, 0) for v in match.groups())


def wait_for(title):
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(proc.stdout.read())
        result = find_window(title)
        if result:
            return result
        time.sleep(.04)
    raise AssertionError(title)


def key(sym):
    code = x.XKeysymToKeycode(d, sym)
    assert code
    for state in [1, 0]:
        xt.XTestFakeKeyEvent(d, code, state, 0)
    x.XSync(d, 0)


out = Path(__file__).resolve().parents[3] / "target/route"


def capture(name):
    _, w, h, left, top = win
    time.sleep(.35)
    image = ImageGrab.grab(xdisplay=display).crop((left, top, left+w, top+h))
    prefix = "window"
    image.save(out / f"{prefix}-{name}.png")
    assert len(image.getcolors(1000000)) >= 10
    return image


def changed(a, b, minimum):
    histogram = ImageChops.difference(a, b).convert("L").histogram()
    assert sum(histogram[16:]) > minimum, sum(histogram[16:])


def move(px):
    xt.XTestFakeMotionEvent(d, 0, win[3] + px, win[4] + 240, 0)
    x.XSync(d, 0)


proc = subprocess.Popen([Path(__file__).with_name("native.sh"),"--window"],
                        stdout=subprocess.PIPE,text=True,
                        env={**os.environ,"SDL_VIDEODRIVER":"x11"})
try:
    win = wait_for("Route | 1 | path | 960x640")
    x.XSetInputFocus(d,win[0],2,0)
    move(240)
    first=capture("start")
    move(720)
    moved=capture("moved")
    changed(first,moved,500)
    for state in [1,0]:
        xt.XTestFakeButtonEvent(d,1,state,0)
    x.XSync(d,0)
    win=wait_for("Route | 1 | hidden | 960x640")
    changed(moved,capture("hidden"),500)
    key(0xff52)
    x.XResizeWindow(d,win[0],768,512)
    x.XSync(d,0)
    win=wait_for("Route | 1 | hidden | 768x512")
    resized=capture("resized")
    key(ord("r"))
    win=wait_for("Route | 2 | hidden | 768x512")
    assert resized.tobytes()==capture("restored").tobytes()
    key(0xff1b)
    print(proc.communicate(timeout=10)[0])
    assert proc.returncode==0
finally:
    if proc.poll() is None:
        proc.terminate()
        proc.wait(timeout=10)
    x.XCloseDisplay(d)
