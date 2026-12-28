"""Drive only the dedicated Xvfb created by check-headless.sh --x11."""
if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

import ctypes as c
import os
from pathlib import Path
import re
import subprocess
import time
import sys

if not os.environ.get("DISPLAY") or os.getenv("PLATFORM_XVFB") != os.environ["DISPLAY"]:
    raise SystemExit("Run check-headless.sh --x11 in a dedicated Xvfb")
x = c.CDLL("libX11.so.6")
test = c.CDLL("libXtst.so.6")
x.XOpenDisplay.restype = c.c_void_p
display = c.c_void_p(x.XOpenDisplay(None))
assert display


def wait(title):
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        if app.poll() is not None:
            raise RuntimeError(app.stdout.read())
        try:
            listing = subprocess.check_output(["xwininfo", "-root", "-tree"], text=True,
                                              stderr=subprocess.STDOUT)
        except subprocess.CalledProcessError as error:
            # A transient SDL window can vanish during the X11 tree walk.
            if "Bad Window" not in error.output and "Bad Drawable" not in error.output:
                raise
            time.sleep(.05)
            continue
        match = re.search(r'(0x[0-9a-f]+) "' + re.escape(title) + '"', listing)
        if match:
            print(title)
            return int(match[1], 16)
        time.sleep(.05)
    raise AssertionError(title)


def key(symbol, states=(1, 0)):
    code = x.XKeysymToKeycode(display, symbol)
    assert code
    for state in states:
        test.XTestFakeKeyEvent(display, code, state, 0)
    x.XSync(display, 0)


if sys.argv[1:2] == ["--present"]:
    app = subprocess.Popen([sys.argv[2], "--interactive"], stdout=subprocess.PIPE, text=True)
    try:
        window = wait("Resize and tap Space")
        x.XSetInputFocus(display, window, 2, 0)
        x.XResizeWindow(display, window, 620, 320)
        key(ord(" "))
        output = app.communicate(timeout=35)[0]
        print(output)
        if app.returncode != 0:
            raise RuntimeError(f"Surface probe failed ({app.returncode})")
    finally:
        if app.poll() is None:
            app.terminate()
            app.wait(timeout=10)
    sys.exit(0)


proof = Path(__file__).resolve().parents[1] / "proof.sh"
app = subprocess.Popen([proof, "native"], stdout=subprocess.PIPE, text=True,
                       env={**os.environ, "SDL_VIDEODRIVER":"x11"})
try:
    window = wait("Action up")
    x.XSetInputFocus(display, window, 2, 0)
    x.XResizeWindow(display, window, 620, 320)
    key(ord("t"))
    wait("Text 0 bytes")
    key(ord("h"))
    wait("Text 1 bytes")
    key(ord("i"))
    wait("Text 2 bytes")
    key(0xffbf)  # F2 selects all
    wait("Selected 2 bytes")
    key(ord("q"))
    wait("Text 1 bytes")
    key(0xffbf)
    wait("Selected 1 bytes")
    x.XSetInputFocus(display, 1, 2, 0)
    x.XSync(display, 0)
    wait("Paused")
    x.XSetInputFocus(display, window, 2, 0)
    x.XSync(display, 0)
    wait("Action up")
    key(ord("t"))
    wait("Text 0 bytes")
    key(0xff0d)  # Return
    wait("Action up")
    for shortcut, title in [("h", "Cursor hidden"), ("f", "Fullscreen")]:
        key(ord(shortcut))
        wait(title)
        key(ord(shortcut))
        wait("Action up")
    key(32, (1,))
    wait("Action down")
    key(32, (0,))
    wait("Action up")
    key(ord("k"), (1,))
    key(ord("j"), (1,))
    wait("Action down")
    key(ord("j"), (0,))
    wait("Action up")
    key(ord("k"), (0,))
    test.XTestFakeMotionEvent(display, 0, 512, 384, 0)
    for state in (1, 0):
        test.XTestFakeButtonEvent(display, 1, state, 0)
    x.XSync(display, 0)
    wait("Captured")
    x.XSetInputFocus(display, 1, 2, 0)
    x.XSync(display, 0)
    wait("Paused")
    x.XSetInputFocus(display, window, 2, 0)
    x.XSync(display, 0)
    wait("Action up")
    key(0xff1b)
    output = app.communicate(timeout=10)[0]
    assert re.search(r"Queue p95 bin [0-9]+ ms", output), output
    assert "Controllers 0" in output and "Loop p95 bin" in output, output
    assert "Window queue peak" in output, output
    assert "Display 1024x768" in output, output
    print(output)
    assert app.returncode == 0 and "Closed at 620x320" in output, output
    app = subprocess.Popen([proof, "services"], stdout=subprocess.PIPE, text=True,
                           env={**os.environ,"SDL_VIDEODRIVER":"x11"})
    window = wait("C copy sample | P inspect paste | Esc exit")
    x.XSetInputFocus(display, window, 2, 0)
    x.XSync(display, 0)
    key(ord("c"))
    wait("Sample copied")
    key(ord("p"))
    wait("Sample matched")
    key(0xff1b)
    if app.wait(timeout=10) != 0:
        raise RuntimeError(f"Native probe exited with {app.returncode}")
finally:
    if app.poll() is None:
        app.terminate()
        app.wait(timeout=10)
    x.XCloseDisplay(display)
