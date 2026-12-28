"""Use only inside the disposable Xvfb launched by run.sh."""
if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

import ctypes as c
import os
import re
import subprocess
import time

from PIL import ImageGrab

if not os.getenv("DISPLAY") or os.getenv("VIEW_TEST_DISPLAY") != os.environ["DISPLAY"]:
    raise SystemExit("Use run.sh in its dedicated Xvfb")
display = os.environ["DISPLAY"]
wayland = os.environ["SDL_VIDEODRIVER"] == "wayland"
title = "Weston Compositor - screen0" if wayland else "Viewport"
x = c.CDLL("libX11.so.6")
xt = c.CDLL("libXtst.so.6")
x.XOpenDisplay.restype = c.c_void_p
d = c.c_void_p(x.XOpenDisplay(None))
assert d
bars, active, paused, mark = (16, 23, 37), (72, 174, 160), (68, 84, 112), (255, 228, 131)


def wait(test):
    for _ in range(160):
        assert proc.poll() is None
        result = test()
        if result:
            return result
        time.sleep(.05)
    raise AssertionError((title, test))


def window():
    tree = subprocess.run(["xwininfo", "-root", "-tree"], text=True, capture_output=True)
    match = re.search(r'(0x[0-9a-f]+) "' + title + r'".*? \d+x\d+\+(\d+)\+(\d+)', tree.stdout)
    if match:
        return tuple(int(i, 0) for i in match.groups())


def pixel(a, b, color):
    wait(lambda: ImageGrab.grab(xdisplay=display).getpixel((left+a, top+b)) == color)


def move(a, b):
    xt.XTestFakeMotionEvent(d, 0, left+a, top+b, 0)
    x.XSync(d, 0)


proc = subprocess.Popen(["./view"])
try:
    win, left, top = wait(window)
    # SDL may recreate the X window while initializing its presentation backend.
    pixel(15, 20, bars)
    win, left, top = wait(window)
    x.XSetInputFocus(d, win, 1, 0)
    move(30, 30)
    edge = 75 if wayland else 60
    pixel(15, edge-1, bars)
    pixel(15, edge, active)
    move(220, 180)
    pixel(214, 174, mark)
    move(30, 30)
    pixel(214, 174, active)
    if not wayland:
        x.XSetInputFocus(d, 1, 1, 0)
        x.XSync(d, 0)
        pixel(15, 120, paused)
        x.XSetInputFocus(d, win, 1, 0)
        x.XResizeWindow(d, win, 720, 270)
        x.XSync(d, 0)
        pixel(119, 100, bars)
        pixel(120, 100, active)
        move(120, 100)
        pixel(120, 100, mark)
        pixel(119, 100, bars)
    key = x.XKeysymToKeycode(d, 0xff1b)
    for down in (1, 0):
        xt.XTestFakeKeyEvent(d, key, down, 0)
    x.XSync(d, 0)
    if proc.wait(timeout=5) != 0:
        raise RuntimeError(f"Native probe exited with {proc.returncode}")
    print("viewport pixels and pointer passed", os.environ["SDL_VIDEODRIVER"])
finally:
    if proc.poll() is None:
        proc.terminate()
        proc.wait()
    if wayland: x.XCloseDisplay(d)

if not wayland:
    proc = subprocess.Popen(["./regions"])
    try:
        title = "Ruler A"
        a, left, top = wait(window)
        pixel(80, 150, paused)
        a, left, top = wait(window)
        title = "Ruler B"
        b, bx, by = wait(window)
        wait(lambda: ImageGrab.grab(xdisplay=display).getpixel((bx+80, by+150)) == paused)
        b, bx, by = wait(window)
        x.XSetInputFocus(d, a, 1, 0)
        move(160, 150)
        pixel(80, 150, paused)
        xt.XTestFakeButtonEvent(d, 1, 1, 0)
        x.XSync(d, 0)
        pixel(160, 150, mark)
        move(80, 150)
        pixel(80, 150, mark)
        pixel(120, 150, active)
        xt.XTestFakeButtonEvent(d, 1, 0, 0)
        x.XResizeWindow(d, a, 400, 360)
        x.XSync(d, 0)
        pixel(80, 180, mark)
        pixel(120, 180, active)
        pixel(80, 150, bars)
        key = x.XKeysymToKeycode(d, ord("j"))
        for down in (1, 0):
            xt.XTestFakeKeyEvent(d, key, down, 0)
        x.XSync(d, 0)
        pixel(100, 180, mark)
        pixel(120, 180, paused)
        x.XSetInputFocus(d, b, 1, 0)
        x.XSync(d, 0)
        pixel(100, 180, paused)
        left, top = bx, by
        move(140, 150)
        for down in (1, 0):
            xt.XTestFakeButtonEvent(d, 1, down, 0)
        x.XSync(d, 0)
        pixel(140, 150, mark)
        key = x.XKeysymToKeycode(d, 0xff1b)
        for down in (1, 0):
            xt.XTestFakeKeyEvent(d, key, down, 0)
        x.XSync(d, 0)
        if proc.wait(timeout=5) != 0:
            raise RuntimeError(f"Native probe exited with {proc.returncode}")
        print("X11 selection, resize, replacement and handoff passed")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        x.XCloseDisplay(d)
