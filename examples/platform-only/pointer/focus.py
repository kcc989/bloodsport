"""Compare X11 focus with Chromium's DOM signals on a dedicated Xvfb."""
if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
import re
import subprocess
from threading import Thread
import time

from playwright.sync_api import sync_playwright

if not os.getenv("DISPLAY") or os.getenv("PLATFORM_XVFB") != os.environ["DISPLAY"]:
    raise SystemExit("Use run.sh in its dedicated Xvfb")
x=c.CDLL("libX11.so.6")
x.XOpenDisplay.restype=c.c_void_p
d=c.c_void_p(x.XOpenDisplay(None))
assert d
root=x.XDefaultRootWindow(d)
peer=x.XCreateSimpleWindow(d,root,0,0,100,100,0,0,0)
x.XMapWindow(d,peer)
x.XSync(d,0)


def focus(window):
    x.XSetInputFocus(d,window,2,0)
    x.XSync(d,0)
    current=c.c_ulong()
    x.XGetInputFocus(d,c.byref(current),c.byref(c.c_int()))
    assert current.value==window


def chromium_window():
    for _ in range(120):
        listing=subprocess.check_output(["xwininfo","-root","-tree"],text=True)
        match=re.search(r'(0x[0-9a-f]+) "FocusContract',listing)
        if match:
            return int(match[1],16)
        time.sleep(.025)
    raise AssertionError("No Chromium window")


with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory="public")) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=False,executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"))
        page=browser.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}/focus.html")
        page.wait_for_function("!!window.testView")
        client=page.context.new_cdp_session(page)
        window=chromium_window()
        for emulate in (False,True):
            focus(window)
            client.send("Emulation.setFocusEmulationEnabled",{"enabled":emulate})
            page.wait_for_function("document.hasFocus()",polling=30,timeout=3000)
            page.evaluate("testView.start()")
            focus(peer)
            if emulate:
                page.wait_for_timeout(200)
                assert page.evaluate("testView.eligible() && testView.armed()")
                page.evaluate("testView.cancel()")
            else:
                page.wait_for_function("!document.hasFocus()",polling=30,timeout=3000)
                assert page.evaluate("!testView.armed() && !testView.eligible()")
            assert page.evaluate("!testView.armed() && !testView.finish()")
            focus(window)
            page.wait_for_function("document.hasFocus()",polling=30,timeout=3000)
            assert not page.evaluate("testView.armed()")
            print("Chromium X11 focus emulation",emulate,"cancelled")
        page.evaluate("testView.missed()")
        browser.close()
    server.shutdown()
x.XDestroyWindow(d,peer)
x.XCloseDisplay(d)
