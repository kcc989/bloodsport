"""Private Xvfb only. Exercise the shipped executables and browser controls."""
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
import subprocess as sp
from threading import Thread
import time

from playwright.sync_api import sync_playwright


if not os.getenv("DISPLAY") or os.getenv("PLATFORM_XVFB") != os.environ["DISPLAY"]:
    raise SystemExit("Run via run.sh check inside its isolated Xvfb")


def replay(data):
    return sp.check_output(["./replay"], input=profile + data).decode().strip()


def save(button, path):
    with page.expect_download() as pending:
        page.click(button)
    pending.value.save_as(path)
    return Path(path).read_bytes()


def native():
    x = c.CDLL("libX11.so.6")
    xt = c.CDLL("libXtst.so.6")
    x.XOpenDisplay.restype = c.c_void_p
    d = c.c_void_p(x.XOpenDisplay(None))
    assert d
    app = sp.Popen(["./native"], stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE,
                   env={**os.environ, "SDL_VIDEODRIVER":"x11"})
    app.stdin.write(profile)
    app.stdin.close()

    def wait(title):
        for _ in range(160):
            if app.poll() is not None:
                raise RuntimeError(app.stderr.read())
            tree = sp.run(["xwininfo","-root","-tree"],capture_output=True,text=True)
            match = re.search(r'(0x[0-9a-f]+) "'+title+'"', tree.stdout)
            if match:
                return int(match[1],16)
            time.sleep(.04)
        raise AssertionError((title,tree.stdout))

    def focus(w):
        x.XSetInputFocus(d,w,2,0)
        x.XSync(d,0)
        time.sleep(.15)

    def key(symbol, states=(1,0)):
        code = x.XKeysymToKeycode(d,symbol)
        for down in states:
            xt.XTestFakeKeyEvent(d,code,down,0)
        x.XSync(d,0)
    try:
        n, s = wait("North 0"), wait("South 0")
        focus(n)
        key(32)
        key(ord("a"))
        assert wait("North 1")==n
        key(0xff1b)
        time.sleep(.12)
        assert hex(n)+' "North' not in sp.check_output(["xwininfo","-root","-tree"],text=True)
        focus(s)
        key(ord("b"),(1,))
        key(ord("c"))
        assert wait("South 1")==s
        time.sleep(.06)
        key(ord("c"))
        key(ord("b"),(0,))
        assert wait("South 2")==s
        key(0xff1b)
        app.wait(timeout=6)
        stderr = app.stderr.read()
        assert app.returncode==0,stderr
        frames=re.search(rb"Frames (\d+) (\d+)",stderr)
        assert frames and min(map(int,frames.groups()))>0,stderr
        return app.stdout.read()
    finally:
        if app.poll() is None:
            app.kill()
            app.wait()
        x.XCloseDisplay(d)


server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory="public"))
Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"))
    page=browser.new_page()
    errors=[]
    page.on("pageerror",lambda error:errors.append(str(error)))
    page.goto(f"http://127.0.0.1:{server.server_port}")
    page.wait_for_selector("canvas[data-score='0']")
    for i,value in enumerate(["4","5","6"]):
        page.locator("select").nth(i).select_option(value)
    page.click("#apply")
    profile=save("#save","keys.bsip")
    assert profile==sp.check_output(["./replay"],input=b"ABC")
    page.reload()
    page.wait_for_selector("canvas[data-score='0']")
    page.set_input_files("#load","keys.bsip")
    page.wait_for_function("document.querySelector('select').value==='4'")
    Path("large").write_bytes(profile+b"x")
    page.set_input_files("#load","large")
    page.get_by_text("Invalid or oversized",exact=False).first.wait_for()
    north,south=page.locator("canvas").all()
    north.click()
    page.wait_for_function("+document.querySelector('canvas').dataset.frames>0")
    page.keyboard.press("Space")
    page.keyboard.press("a")
    south.click()
    page.keyboard.down("b")
    north.click()
    page.keyboard.up("b")
    south.click()
    frames=north.get_attribute("data-frames")
    page.keyboard.press("c")
    assert south.get_attribute("data-score")=="0"
    page.keyboard.press("b+c")
    page.wait_for_timeout(100)
    assert int(south.get_attribute("data-frames"))>0
    assert north.get_attribute("data-frames")==frames
    page.keyboard.press("Escape")
    assert south.get_attribute("data-closed")=="true"
    north.click()
    page.keyboard.press("a")
    assert north.get_attribute("data-score")=="2" and south.get_attribute("data-score")=="1"
    recording=save("#log","session.bsir")
    assert replay(recording)=="North 2 South 1"
    data=native()
    assert replay(data)=="North 1 South 2"
    Path("native.bsir").write_bytes(data)
    page.set_input_files("#inspect","native.bsir")
    page.get_by_text("North 1 South 2",exact=True).wait_for()
    north.click()
    north.evaluate("""canvas=>{
        for(let i=0;i<520;i++)
            canvas.dispatchEvent(new KeyboardEvent(i%2?'keyup':'keydown',{code:'KeyA',bubbles:true}));
    }""")
    page.get_by_text("Recording full",exact=False).first.wait_for()
    full=save("#log","full.bsir")
    assert len(full)==16400 and replay(full).endswith("South 1")
    assert sp.run(["./replay"],input=profile+full+b"x",capture_output=True).returncode!=0
    assert not errors,errors
    browser.close()
server.shutdown()
print("Two hosts: identical ABC profile, live focus, pacing, close one, BSIR both directions passed")
