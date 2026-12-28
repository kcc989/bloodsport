"""Inject pointer and keyboard input only inside run.sh's disposable X server."""
if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

import ctypes as c
import os
import re
import subprocess
import time

if not os.getenv("DISPLAY") or os.getenv("PLATFORM_XVFB")!=os.environ["DISPLAY"]:
    raise SystemExit("Use run.sh in its dedicated Xvfb")
x=c.CDLL("libX11.so.6")
xt=c.CDLL("libXtst.so.6")
x.XOpenDisplay.restype=c.c_void_p
d=c.c_void_p(x.XOpenDisplay(None))
assert d
root=x.XDefaultRootWindow(d)


def wait(title):
    for _ in range(150):
        assert app.poll() is None, title
        listing=subprocess.check_output(["xwininfo","-root","-tree"],text=True)
        match=re.search(r'(0x[0-9a-f]+) "' + title + '"',listing)
        if match:
            return int(match[1],16)
        time.sleep(.025)
    raise AssertionError(title)


app=subprocess.Popen(["./probe"])
try:
    window=wait("ContractReady")
    x.XSetInputFocus(d,window,2,0)
    for symbol in (49,48,0xff0d,0xff08,0xffe1,0xffe4,0xffbe,0xff50,ord('q')):
        code=x.XKeysymToKeycode(d,symbol)
        assert code
        for state in (1,0):
            if not xt.XTestFakeKeyEvent(d,code,state,0):
                raise RuntimeError(f"XTest failed for key {code}, state {state}")
    x.XSync(d,0)
    if app.wait(timeout=5)!=0:
        raise RuntimeError(f"Contract probe exited with {app.returncode}")
    print("SDL/X11 contract passed")
finally:
    if app.poll() is None:
        app.kill()
        app.wait()
    x.XCloseDisplay(d)
