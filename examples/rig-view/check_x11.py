"""Only run inside a dedicated 1024x768 Xvfb. Uses XTest on this display."""
import ctypes as c
import os
from pathlib import Path
import re
import subprocess
import time

from PIL import ImageGrab, ImageChops

weston = os.environ.get("RIG_WESTON") == "1"
display = os.environ["DISPLAY"]
if os.environ.get("RIG_XVFB") != display:
    raise SystemExit("Set RIG_XVFB to the dedicated Xvfb DISPLAY")
x = c.CDLL("libX11.so.6")
xt = c.CDLL("libXtst.so.6")
x.XOpenDisplay.restype = c.c_void_p
d = c.c_void_p(x.XOpenDisplay(None))
assert d


def find_window(title):
    try:
        listing = subprocess.check_output(["xwininfo", "-root", "-tree"], text=True, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as error:
        # A transient SDL window can disappear while xwininfo walks the tree.
        if "Bad Window" in error.stderr and proc.poll() is None:
            return None
        raise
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
            if weston:
                # Weston maps the output before the client submits its first frame.
                pixels = ImageGrab.grab(xdisplay=display).crop((0, 0, 960, 540))
                if len(pixels.getcolors(1000000)) <= 20:
                    time.sleep(.1)
                    continue
            return result
        time.sleep(.04)
    raise AssertionError(title)


def key(sym):
    code = x.XKeysymToKeycode(d, sym)
    assert code
    for state in [1, 0]:
        xt.XTestFakeKeyEvent(d, code, state, 0)
    x.XSync(d, 0)


out = Path(__file__).resolve().parents[2] / "target/rig-view"


def capture(name, expected=None, previous=None, threshold=16, minimum=15000):
    _, w, h, left, top = win
    time.sleep(.85 if os.environ.get("RIG_SHELL") == "1" else .35)
    deadline=time.monotonic()+10
    while True:
        image = ImageGrab.grab(xdisplay=display).crop((left, top, left+w, top+h))
        # XTest delivery can finish before the GPU presents the pan.
        if previous is not None:
            histogram=ImageChops.difference(previous,image).convert("L").histogram()
            if sum(histogram[threshold:])>minimum:
                break
        elif expected is None or image.tobytes()==expected.tobytes():
            break
        if time.monotonic()>=deadline:
            raise AssertionError(f"{name} never presented the expected frame")
        time.sleep(.1)
    prefix = "wayland" if weston else "window"
    image.save(out / f"{prefix}-{name}.png")
    if name in ("mask","flip"):
        # Nine PCF taps give ten possible grayscale values plus sky.
        assert 8 <= len(image.getcolors(1000000)) <= 11
    elif name != "culled":
        assert len(image.getcolors(1000000)) > 20
    return image


def changed(a, b, minimum, threshold=16):
    histogram = ImageChops.difference(a, b).convert("L").histogram()
    assert sum(histogram[threshold:]) > minimum, sum(histogram[threshold:])


def move(px):
    xt.XTestFakeMotionEvent(d, 0, win[3] + px, win[4] + 240, 0)
    x.XSync(d, 0)


proc = subprocess.Popen([Path(__file__).with_name("native.sh"), "--window"],
                        stdout=subprocess.PIPE, text=True,
                        env={**os.environ, "SDL_VIDEODRIVER": "wayland" if weston else "x11"})
try:
    # Kiosk shell exposes only the compositor title. Check scene state via pixels.
    win = wait_for("Weston Compositor - screen0" if weston else
                   "Survey crew | Orbit | 1 rig | shadows on | 960x540")
    x.XSetInputFocus(d, win[0], 2, 0)
    move(480)
    changed(capture("play"), capture("play-more"), 1000)
    for state in [1, 0]:
        xt.XTestFakeButtonEvent(d, 1, state, 0)
    x.XSync(d, 0)
    if not weston:
        wait_for("Survey crew | Scrub | 1 rig | shadows on | 960x540")
    # The quarter and three-quarter running poses have nearly identical silhouettes.
    move(1 if os.environ.get("RIG_KNIGHT") == "1" else 240)
    right = capture("right")
    assert right.tobytes() == capture("paused").tobytes()
    move(720)
    left = capture("left")
    changed(right, left, 10000)
    if os.environ.get("RIG_PAINT") == "1":
        for letter in "nmgebqfh":
            key(ord(letter))
            changed(left,capture("finish-"+letter),4000,4)
            key(ord(letter))
        assert left.tobytes()==capture("original").tobytes()
        for n in [0,1,4,8,16]:
            key(ord("l"))
            changed(left,capture(f"lamps-{n}"),5000)
        key(ord("l"))
        capture("lamps-reset",expected=left)
        key(ord("t"))
        spot=capture("spot",previous=left)
        changed(left,spot,5000)
        key(ord("c"))
        small=capture("many-64-4",previous=spot,threshold=4,minimum=3000)
        changed(spot,small,3000,4)
        if os.environ.get("RIG_FULL")=="1":
            key(ord("a"))
            full=capture("full-64",previous=small,threshold=4,minimum=3000)
            changed(small,full,3000,4)
            key(ord("a"))
            capture("full-reset",expected=small)
        key(ord("l"))
        medium=capture("many-64-16",previous=small,threshold=4,minimum=3000)
        changed(small,medium,3000,4)
        key(ord("c"))
        large=capture("many-256-16",previous=medium,threshold=2,minimum=1000)
        changed(medium,large,1000,2)
        key(ord("i"))
        split=capture("ranges",previous=large,threshold=2,minimum=1000)
        changed(large,split,1000,2)
        key(ord("i"))
        capture("range-reset",expected=large)
        key(ord("c"))
        key(ord("l"))
        key(ord("l"))
        capture("many-reset",expected=spot)
        key(ord("u"))
        changed(spot,capture("bypass",previous=spot),3000,4)
        key(ord("u"))
        key(ord("d"))
        mask=capture("mask",previous=spot)
        key(ord("y"))
        changed(mask,capture("flip",previous=mask),10000)
        key(ord("t"))
        capture("spot-reset",expected=left)
        key(ord("r"))
        time.sleep(1)
        assert left.tobytes()==capture("rebuilt").tobytes()
    if os.environ.get("RIG_STUDIO") == "1":
        for letter in "dpt":
            key(ord(letter))
            changed(left, capture(f"without-{letter}"), 500)
            key(ord(letter))
        assert left.tobytes() == capture("restored").tobytes()
    key(ord("s"))
    if not weston:
        wait_for("Survey crew | Scrub | 1 rig | shadows off | 960x540")
    changed(left, capture("flat"), 5000)
    key(ord("s"))
    key(ord("3"))
    if not weston:
        wait_for("Survey crew | Scrub | 50 rigs | shadows on | 960x540")
    crowd = capture("50")
    changed(left, crowd, 15000)
    for _ in range(12):
        key(0xff53)  # Right
    changed(crowd, capture("culled",previous=crowd), 15000)
    key(0xff50)  # Home
    capture("home",expected=crowd)
    if not weston:
        x.XResizeWindow(d, win[0], 640, 400)
        x.XSync(d, 0)
        win = wait_for("Survey crew | Scrub | 50 rigs | shadows on | 640x400")
        capture("resize")
    key(0xff1b)
    log=proc.communicate(timeout=10)[0]
    print(log)
    if os.environ.get("RIG_PAINT")=="1":
        assert log.count("Adapter ")==2
    assert proc.returncode == 0
    if not weston:
        assert not find_window("Survey crew | Scrub | 50 rigs | shadows on | 640x400")
finally:
    if proc.poll() is None:
        proc.terminate()
        proc.wait(timeout=10)
    x.XCloseDisplay(d)
