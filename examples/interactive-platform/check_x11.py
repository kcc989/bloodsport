"""Only run inside a dedicated 1024x768 Xvfb. Uses XTest on this display."""
import ctypes as c
import os
from pathlib import Path
import re
import subprocess
import time
import sys

from PIL import ImageGrab

display = os.environ["DISPLAY"]
if os.environ.get("LAUNCH_XVFB") != display:
    raise SystemExit("Set LAUNCH_XVFB to the dedicated Xvfb DISPLAY")
x = c.CDLL("libX11.so.6")
xt = c.CDLL("libXtst.so.6")
x.XOpenDisplay.restype = c.c_void_p
d = c.c_void_p(x.XOpenDisplay(None))
assert d


def find_window(title):
    for attempt in range(4):
        try:
            listing = subprocess.check_output(["xwininfo", "-root", "-tree"], text=True,
                                              stderr=subprocess.PIPE)
            break
        except subprocess.CalledProcessError as error:
            # A temporary SDL window can disappear during xwininfo's traversal.
            if attempt == 3 or not any(msg in error.stderr for msg in ("Bad Window", "Bad Drawable")):
                raise
            time.sleep(.02)
    match = re.search(r'(0x[0-9a-f]+) "' + re.escape(title) + r'".*? (\d+)x(\d+)\+(\d+)\+(\d+)', listing)
    if match:
        return tuple(int(v, 0) for v in match.groups())


def wait_for(title):
    deadline = time.monotonic() + 25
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


def center(window):
    _, w, h, left, top = window
    pixels = ImageGrab.grab(xdisplay=display)
    rows = [y for y in range(h) if pixels.getpixel((left + w // 2, top + y))[1] > 105]
    return (rows[0] + rows[-1]) / (2 * h) if rows else -1


def observe(window, low, high):
    start = time.monotonic()
    while time.monotonic() - start < 6:
        y = center(window)
        if low < y < high:
            print(f"Triangle center {y:.3f} after {time.monotonic() - start:.3f}s")
            return
        time.sleep(.01)
    raise AssertionError((low, high, y))


def verify_pair():
    # Without a window manager both windows open at the same place.
    for name, column in (("Left", 50), ("Right", 540)):
        window = wait_for(f"{name} | {'Paused' if name == 'Left' else 'Space to jump'} | 400x300")
        x.XMoveWindow(d, window[0], column, 100)
        x.XSync(d, 0)
    time.sleep(.2)
    right = wait_for("Right | Space to jump | 400x300")
    left = wait_for("Left | Paused | 400x300")
    observe(right, .824, .84)
    time.sleep(.2)
    baseline = center(left)
    key(0x20)
    observe(right, .08, .55)
    assert center(left) == baseline
    x.XSetInputFocus(d, left[0], 2, 0)
    x.XSync(d, 0)
    wait_for("Right | Paused | 400x300")
    wait_for("Left | Space to jump | 400x300")
    observe(left, .824, .84)
    time.sleep(.15)
    key(0x20)
    observe(left, .08, .55)
    key(0xff1b)
    deadline = time.monotonic() + 5
    while find_window("Left | Space to jump | 400x300"):
        assert time.monotonic() < deadline
        time.sleep(.02)
    x.XSetInputFocus(d, right[0], 2, 0)
    x.XSync(d, 0)
    wait_for("Right | Space to jump | 400x300")
    observe(right, .824, .84)
    time.sleep(.15)
    key(0x20)
    observe(right, .08, .55)
    key(0xff1b)


def verify_single():
    win = wait_for("Launch | Space to jump | 640x400")
    x.XSetInputFocus(d, win[0], 2, 0)
    x.XSync(d, 0)
    observe(win, .824, .84)
    time.sleep(.15)
    key(ord("r"))
    key(0x20)
    observe(win, .08, .55)
    x.XSetInputFocus(d, 1, 2, 0)
    x.XSync(d, 0)
    wait_for("Launch | Paused | 640x400")
    time.sleep(.1)
    paused = center(win)
    time.sleep(.25)
    assert 0 < paused < .6 and center(win) == paused
    x.XResizeWindow(d, win[0], 512, 320)
    x.XSync(d, 0)
    win = wait_for("Launch | Paused | 512x320")
    observe(win, paused - .02, paused + .02)
    x.XSetInputFocus(d, win[0], 2, 0)
    x.XSync(d, 0)
    wait_for("Launch | Space to jump | 512x320")
    observe(win, .824, .84)
    time.sleep(.15)
    xt.XTestFakeMotionEvent(d, 0, win[3] + 100, win[4] + 100, 0)
    for state in [1, 0]:
        xt.XTestFakeButtonEvent(d, 1, state, 0)
    x.XSync(d, 0)
    observe(win, .08, .55)
    key(0xff1b)


pair = sys.argv[1:] == ["--pair"]
command = [Path(__file__).with_name("native.sh")]
# Keep dependency compilation outside the window startup timeout.
subprocess.run(command + ["--build"], check=True)
native = Path(__file__).resolve().parents[2] / "target/interactive-platform/native"
shader = Path(__file__).resolve().parents[2] / "vendor/bloodshot/src/linux/geometry.wgsl.inc"
proc = subprocess.Popen([native / "launch", shader] + (["--pair"] if pair else []),
                        stdout=subprocess.PIPE, text=True,
                        env={**os.environ, "SDL_VIDEODRIVER": "x11"})
try:
    if pair:
        verify_pair()
    else:
        verify_single()
    out = proc.communicate(timeout=10)[0]
    print(out)
    if not pair:
        assert re.search(r"Launch \| rebuilt renderer at tick [1-9]", out)
    assert proc.returncode == 0 and out.endswith("Stopped\n")
    assert not find_window("Right | Space to jump | 400x300" if pair else "Launch | Space to jump | 512x320")
finally:
    if proc.poll() is None:
        proc.terminate()
        proc.wait(timeout=10)
    x.XCloseDisplay(d)
