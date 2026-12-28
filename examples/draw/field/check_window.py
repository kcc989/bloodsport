"""Run on a dedicated Xvfb after generating the SwiftShader reference frames."""
import ctypes as c
import os
from pathlib import Path
import re
import subprocess
import time

from PIL import ImageGrab

display=os.environ["DISPLAY"]
if os.environ.get("FIELD_XVFB")!=display:
    raise SystemExit("Set FIELD_XVFB to the dedicated Xvfb DISPLAY")
x=c.CDLL("libX11.so.6")
xt=c.CDLL("libXtst.so.6")
x.XOpenDisplay.restype=c.c_void_p
d=c.c_void_p(x.XOpenDisplay(None))
assert d
out=Path(__file__).resolve().parents[3]/"target/field"


def key(sym):
    code=x.XKeysymToKeycode(d,sym)
    assert code
    for state in (1,0):
        xt.XTestFakeKeyEvent(d,code,state,0)
    x.XSync(d,0)


def verify(name,depth,ink):
    expected=(out/f"{name}.rgba").read_bytes()
    deadline=time.monotonic()+25
    while time.monotonic()<deadline:
        if proc.poll() is not None:
            raise RuntimeError("Window exited early")
        tree=subprocess.check_output(["xwininfo","-root","-tree"],text=True)
        found=re.search(r'(0x[0-9a-f]+) "Print layers .*?'+depth+r'.*?'+ink+r'".*?512x320\+(\d+)\+(\d+)',tree)
        if found:
            window,left,top=(int(v,0) for v in found.groups())
            x.XSetInputFocus(d,window,1,0)
            x.XSync(d,0)
            image=ImageGrab.grab(xdisplay=display).crop((left,top,left+512,top+320))
            if image.convert("RGBA").tobytes()==expected:
                image.save(out/f"window-{name}.png")
                print(name,"matched")
                return
        time.sleep(.08)
    raise AssertionError(name)


proc=subprocess.Popen([Path(__file__).with_name("native.sh"),"--window"])
try:
    verify("loaded","loaded","coral")
    key(ord("d"))
    verify("cleared","cleared","coral")
    key(ord("d"))
    key(ord("s"))
    verify("swapped","loaded","mint")
    key(0xff1b)
    assert proc.wait(timeout=10)==0
finally:
    if proc.poll() is None:
        proc.terminate()
        proc.wait()
    x.XCloseDisplay(d)
