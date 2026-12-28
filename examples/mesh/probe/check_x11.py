"""Only run inside a dedicated 1024x768 Xvfb. Uses XTest on this display."""
import ctypes as c
import os
from pathlib import Path
import re
import subprocess
import time

from PIL import ImageGrab, ImageChops, Image

display = os.environ["DISPLAY"]
if os.environ.get("PROBE_XVFB") != display:
    raise SystemExit("Set PROBE_XVFB to the dedicated Xvfb DISPLAY")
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


out = Path(__file__).resolve().parents[3] / "target/probe"


def capture(name):
    _, w, h, left, top = win
    time.sleep(.35)
    image = ImageGrab.grab(xdisplay=display).crop((left, top, left+w, top+h))
    prefix = "window"
    image.save(out / f"{prefix}-{name}.png")
    assert len(image.getcolors(1000000)) >= 10
    return image



def click(px,py):
    xt.XTestFakeMotionEvent(d,0,win[3]+px,win[4]+py,0)
    for state in [1,0]:
        xt.XTestFakeButtonEvent(d,1,state,0)
    x.XSync(d,0)


def compare(name):
    got=capture(name).convert("RGB")
    expected=Image.frombytes("RGBA",got.size,(out/f"{name}.rgba").read_bytes()).convert("RGB")
    delta=ImageChops.difference(got,expected).convert("L")
    count=sum(delta.histogram()[6:])
    print(name,count)
    assert count<1000


proc = subprocess.Popen([Path(__file__).with_name("native.sh"),"--window"],
                        stdout=subprocess.PIPE,text=True,
                        env={**os.environ,"SDL_VIDEODRIVER":"x11"})
try:
    win=wait_for("Probe | 1 | 960x640 | Tick 0 | Pick 0 | wire contour | paused")
    x.XSetInputFocus(d,win[0],2,0)
    compare("start")
    click(480,320)
    wait_for("Probe | 1 | 960x640 | Tick 0 | Pick 3 | wire contour | paused")
    compare("pick")
    for i in range(1,9):
        key(ord("n"))
        wait_for(f"Probe | 1 | 960x640 | Tick {i} | Pick 3 | wire contour | paused")
    compare("motion")
    key(ord("w"))
    wait_for("Probe | 1 | 960x640 | Tick 8 | Pick 3 | solid contour | paused")
    compare("solid")
    key(ord("c"))
    wait_for("Probe | 1 | 960x640 | Tick 8 | Pick 3 | solid plain | paused")
    compare("bypass")
    key(0xff53)
    compare("plain")
    x.XResizeWindow(d,win[0],751,515)
    x.XSync(d,0)
    win=wait_for("Probe | 1 | 751x515 | Tick 8 | Pick 3 | solid plain | paused")
    resized=capture("resized")
    key(0xffc2)
    win=wait_for("Probe | 2 | 751x515 | Tick 8 | Pick 3 | solid plain | paused")
    assert resized.tobytes()==capture("restored").tobytes()
    raw=out/"snapshot.rgba"
    before=raw.stat().st_mtime_ns if raw.exists() else 0
    key(ord("s"))
    for _ in range(100):
        if raw.exists() and raw.stat().st_mtime_ns>before and raw.stat().st_size==751*515*4:
            break
        time.sleep(.05)
    else:
        raise AssertionError("Snapshot failed")
    assert Image.frombytes("RGBA",resized.size,raw.read_bytes()).convert("RGB").tobytes()==resized.convert("RGB").tobytes()
    key(ord(" "))
    time.sleep(1)
    key(ord(" "))
    assert capture("played").tobytes()!=resized.tobytes()
    key(ord("r"))
    wait_for("Probe | 2 | 751x515 | Tick 0 | Pick 0 | solid plain | paused")
    click(375,257)
    wait_for("Probe | 2 | 751x515 | Tick 0 | Pick 3 | solid plain | paused")
    click(50,80)
    wait_for("Probe | 2 | 751x515 | Tick 0 | Pick 0 | solid plain | paused")
    key(0xff1b)
    print(proc.communicate(timeout=10)[0])
    assert proc.returncode==0
finally:
    if proc.poll() is None:
        proc.terminate()
        proc.wait(timeout=10)
    x.XCloseDisplay(d)
