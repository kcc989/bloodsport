"""Run on a dedicated Xvfb after generating the SwiftShader reference frames."""
import ctypes as c
import os
from pathlib import Path
import re
import subprocess
import time

from PIL import ImageGrab, Image, ImageChops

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
    canopy=name.startswith("canopy-")
    title="Silk" if name.startswith("silk-") else "Canopy" if canopy else "Aperture" if name.startswith("dust-") else "Print layers"
    deadline=time.monotonic()+90
    while time.monotonic()<deadline:
        if proc.poll() is not None:
            raise RuntimeError("Window exited early")
        tree=subprocess.check_output(["xwininfo","-root","-tree"],text=True)
        found=re.search(r'(0x[0-9a-f]+) "'+title+r' .*?'+depth+r'.*?'+ink+r'".*?512x320\+(\d+)\+(\d+)',tree)
        if found:
            window,left,top=(int(v,0) for v in found.groups())
            x.XSetInputFocus(d,window,1,0)
            x.XSync(d,0)
            image=ImageGrab.grab(xdisplay=display).crop((left,top,left+512,top+320))
            pixels=Image.frombytes("RGBA",(512,320),expected).convert("RGB")
            diff=ImageChops.difference(image.convert("RGB"),pixels)
            error=max(high for _,high in diff.getextrema())
            # Compare the two software drivers after linear UNORM blending and
            # sRGB encoding. Bound both sparse dark-channel outliers and drift.
            match=error<=(2 if canopy else 0)
            if title=="Silk":
                mean=sum(i%256*n for i,n in enumerate(diff.histogram()))/(512*320*3)
                match=error<=16 and mean<=0.05
            if match:
                image.save(out/f"window-{name}.png")
                print(name,"max channel error",error)
                return left,top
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
    proc=subprocess.Popen([Path(__file__).with_name("native.sh"),"--canopy"])
    verify("canopy-hard","hard","Sun 16")
    key(ord("f"))
    verify("canopy-linear","linear","Sun 16")
    key(ord("f"))
    verify("canopy-wide","wide","Sun 16")
    for _ in range(12):
        key(0xff53)
    key(ord("b"))
    verify("canopy-shifted","wide","B: 15 .*Sun 28")
    key(0xff1b)
    assert proc.wait(timeout=10)==0
    proc=subprocess.Popen([Path(__file__).with_name("native.sh"),"--aperture"])
    left,top=verify("dust-0","256,160","Step 0 .* 2560")
    xt.XTestFakeMotionEvent(d,0,left+120,top+96,0)
    x.XSync(d,0)
    verify("dust-1","120,96","Step 0 .* 2560")
    key(0x20)
    verify("dust-2","120,96","Step 1 .* 2560")
    key(ord("n"))
    verify("dust-3","120,96","Step 1 .* 0")
    key(0xff1b)
    assert proc.wait(timeout=10)==0
    proc=subprocess.Popen([Path(__file__).with_name("native.sh"),"--silk"])
    verify("silk-0","1100 ms","Flags 15")
    key(ord("t"))
    verify("silk-1","1100 ms","Flags 13")
    key(ord("e"))
    verify("silk-2","1100 ms","Flags 12")
    key(0xff1b)
    assert proc.wait(timeout=10)==0
finally:
    if proc.poll() is None:
        proc.terminate()
        proc.wait()
    x.XCloseDisplay(d)
