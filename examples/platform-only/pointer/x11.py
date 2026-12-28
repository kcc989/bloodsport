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


def key(letter,title):
    code=x.XKeysymToKeycode(d,ord(letter) if letter else 0xff1b)
    for state in (1,0):
        xt.XTestFakeKeyEvent(d,code,state,0)
    x.XSync(d,0)
    if title:
        wait(title)


def move(px,py):
    xt.XTestFakeMotionEvent(d,0,px,py,0)
    x.XSync(d,0)
    time.sleep(.04)
    fields=[c.c_ulong(),c.c_ulong()]+[c.c_int() for _ in range(5)]
    assert x.XQueryPointer(d,root,*[c.byref(i) for i in fields])
    return fields[2].value,fields[3].value


app=subprocess.Popen(["./probe"])
try:
    window=wait("Free")
    x.XMoveWindow(d,window,100,100)
    x.XSetInputFocus(d,window,2,0)
    move(180,180)
    key("c","Confined")
    assert move(900,700)==(419,299)
    x.XResizeWindow(d,window,230,160)
    x.XSync(d,0)
    wait("Resized")
    assert move(900,700)==(329,259)
    key("m","Menu")
    assert move(900,700)==(900,700)
    move(180,180)
    key("r","Relative")
    key("m","Menu")
    key("c","Confined")
    x.XSetInputFocus(d,root,2,0)
    x.XSync(d,0)
    wait("Blur")
    assert move(900,700)==(900,700)
    x.XSetInputFocus(d,window,2,0)
    move(180,180)
    key("c","Confined")
    key(None,None)
    if app.wait(timeout=5) != 0:
        raise RuntimeError(f"Native probe exited with {app.returncode}")
    assert move(900,700)==(900,700)
    print("XTest confinement, resize, menu, relative conflict, blur and close passed")
finally:
    if app.poll() is None:
        app.kill()
        app.wait()
    x.XCloseDisplay(d)
