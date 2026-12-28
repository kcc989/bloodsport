"""Operate the staged public application inside the disposable Xvfb only."""
if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
import struct
import subprocess as sp
import tempfile
from threading import Thread
import time
import zlib

from playwright.sync_api import sync_playwright
from timing import verify_timing


if not os.getenv("DISPLAY") or os.getenv("PULSE_DISPLAY") != os.environ["DISPLAY"]:
    raise SystemExit("Use ./run.sh check with private Xvfb")


def validate(data):
    assert data[-12:] == struct.pack("<4sII", b"BSIC", 65536, zlib.crc32(data[:-12]))
    rows = list(struct.iter_unpack("<QQIIii", data[16:-12]))
    assert rows[0][0] == 0 and all(row[2] == 14 for row in rows)
    assert all(row[3] in (1, 2, 4, 5) for row in rows)
    assert [row[4] for row in rows if row[3] == 1] == [14, 14]


def record(path, timing=False, live=False):
    x, xt = c.CDLL("libX11.so.6"), c.CDLL("libXtst.so.6")
    x.XOpenDisplay.restype = c.c_void_p
    display = c.c_void_p(x.XOpenDisplay(None))
    assert display
    command = ["./pulse-app","record",config,str(path.resolve())]
    if timing:
        command = ["./pulse-app","timing"]
    elif live:
        command = ["./pulse-app","live",remap]
    app = sp.Popen(command,
                   env={**os.environ,"SDL_VIDEODRIVER":"x11"}, stdout=sp.PIPE, stderr=sp.PIPE)

    def wait(pattern):
        for _ in range(140):
            if app.poll() is not None:
                raise AssertionError(app.communicate())
            tree = sp.run(["xwininfo","-root","-tree"],text=True,capture_output=True)
            match = re.search(r'(0x[0-9a-f]+) "Pulse · '+pattern, tree.stdout)
            if match:
                return int(match[1],16)
            time.sleep(.04)
        raise AssertionError((pattern,tree.stdout))

    def key(keysym, states=(1,0)):
        code = x.XKeysymToKeycode(display,keysym)
        for state in states:
            xt.XTestFakeKeyEvent(display,code,state,0)
        x.XSync(display,0)

    def focus(target):
        x.XSetInputFocus(display,target,2,0)
        x.XSync(display,0)

    try:
        if timing:
            window = wait("Timing")
            focus(window)
            wait("Timing Live")
            x.XResizeWindow(display,window,612,242)
            x.XSync(display,0)
            key(ord("k"),(1,))
            time.sleep(.32)
            focus(1)
            wait("Timing Paused")
            key(ord("k"),(0,))
            time.sleep(.25)
            focus(window)
            wait("Timing Live")
            key(ord("k"))
            time.sleep(.15)
            key(0xff1b)
            stdout,stderr = app.communicate(timeout=5)
            assert app.returncode==0 and stdout,stderr
            return list(struct.iter_unpack("<QiiiQ",stdout))
        window = wait("(?:Paused|Live)")
        focus(window)
        wait("Live · 0/0 · Beat [1-9]")
        if live:
            key(ord("k"))
            key(ord("j"),(1,))
            wait("Live · 1/0")
            key(0x20,(1,))
            wait("Suspended · 1/1 · Beat 0")
            # A held Space can emit repeated keydown events on X11.
            until=time.monotonic()+1.25
            while time.monotonic()<until:
                tree=sp.check_output(["xwininfo","-root","-tree"],text=True,timeout=2)
                assert "Pulse · Suspended" in tree,tree
                time.sleep(.04)
            key(0x20,(0,))
            key(ord("j"),(0,))
            x.XResizeWindow(display,window,390,620)
            focus(1)
            focus(window)
            key(ord("j"))
            key(0x20)
            wait("Live · 1/1 · Beat [1-9]")
            key(0xff1b)
            stdout,stderr = app.communicate(timeout=5)
            assert app.returncode==0 and b"Live 1/1" in stdout and b"No recording saved" in stdout,stderr
            assert not path.exists()
            return
        key(ord("j"))
        key(ord("k"),(1,))
        wait("Live · 1/0")
        focus(1)
        wait("Paused · 1/1 · Beat 0")
        key(ord("k"),(0,))
        time.sleep(.35)
        wait("Paused · 1/1 · Beat 0")
        focus(window)
        wait("Live · 1/1 · Beat [1-9]")
        key(ord("k"))
        wait("Live · 2/2")
        key(0xff1b)
        stdout, stderr = app.communicate(timeout=6)
        assert app.returncode == 0 and b"Saved" in stdout,(stdout,stderr)
        validate(path.read_bytes())
    finally:
        if app.poll() is None:
            app.terminate()
            app.wait(timeout=5)
        x.XCloseDisplay(display)


def replay(path, valid=True):
    run = sp.run(["./pulse-app","replay",config,str(path)],capture_output=True,timeout=5)
    for schedule in ("exact", "10ms"):
        headless = sp.run(["./pulse-replay","K4",schedule], input=path.read_bytes(),
                          capture_output=True,timeout=5)
        if valid:
            assert headless.returncode==0 and headless.stdout.startswith(b"Replay 2/2 held=0 batches="),headless
        else:
            assert headless.returncode and not headless.stdout,headless
    if valid:
        assert run.returncode == 0 and run.stdout == b"Replay 2/2\n", run
    else:
        assert run.returncode and not run.stdout,run


def mobile(browser,url,path):
    page=browser.new_page(has_touch=True,is_mobile=True,device_scale_factor=2,
                          viewport={"width":360,"height":740})
    page.set_default_timeout(5000)
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.add_init_script("""window.pad={index:0,id:"fixture",connected:true,mapping:"standard",
      axes:[],buttons:[{pressed:false}]};
      navigator.getGamepads=()=>{if(window.denied)throw new DOMException("fixture","SecurityError");
        return pad.connected?[pad]:[]};""")
    page.goto(url)
    page.tap("#start")
    page.get_by_text("South button",exact=False).wait_for()
    canvas=page.locator("canvas")
    def sized():
        page.wait_for_function("""()=>{
          const c=document.querySelector("canvas");
          return c.width===c.clientWidth*2 && c.height===c.clientHeight*2 &&
            document.documentElement.scrollWidth<=innerWidth;
        }""")
    sized()
    canvas.tap()
    page.get_by_text("Live · 1/1",exact=False).wait_for()
    page.evaluate("pad.buttons[0].pressed=true")
    page.get_by_text("Live · 2/1",exact=False).wait_for()
    page.keyboard.press("k")
    page.evaluate("pad.connected=false")
    page.get_by_text("Live · 2/2",exact=False).wait_for()
    with page.expect_download() as download:
        page.tap("#download")
    download.value.save_as(path)
    replay(path)
    page.set_viewport_size({"width":740,"height":360})
    sized()
    page.evaluate("denied=true")
    canvas.focus()
    page.get_by_text("Pad access denied",exact=False).wait_for()
    page.keyboard.down("k")
    page.get_by_text("Live · 3/2",exact=False).wait_for()
    page.tap("#pause")
    page.keyboard.up("k")
    page.get_by_text("Paused · 3/3 · Beat 0",exact=False).wait_for()
    canvas.tap()
    page.keyboard.press("k")
    page.tap("#pause")
    page.get_by_text("Live · 3/3",exact=False).wait_for()
    canvas.tap()
    page.get_by_text("Live · 4/4",exact=False).wait_for()
    page.tap("#stop")
    page.get_by_text("Stopped").wait_for()
    assert not errors,errors
    page.close()
    print("Mobile touch, pad disconnect, denied access, rotation, explicit resume and replay passed")


with tempfile.TemporaryDirectory(dir=".") as tmp:
    folder = Path(tmp).resolve().relative_to(Path.cwd())
    native, web = folder/"native.bsic", folder/"web.bsic"
    # Keep the developer's pulse.cfg independent of the conformance fixtures.
    config,remap = folder/"default.cfg",folder/"remap.cfg"
    config.write_bytes(b"K4")
    remap.write_bytes(b"J6")
    for mode, message in [(["live",config],b"SDL display"),
                          (["live","../pulse.cfg"],b"relative config"),
                          (["record",config,"relative.bsic"],b"absolute path")]:
        bad = sp.run(["./pulse-app",*mode],timeout=5,capture_output=True,
                     env={**os.environ,"SDL_VIDEODRIVER":"missing-driver"})
        assert bad.returncode and message in bad.stderr,bad
    record(native,live=True)
    trace=record(native,timing=True)
    record(native)
    replay(native)
    malformed = folder/"invalid.bsic"
    malformed.write_bytes(native.read_bytes()[:-1])
    replay(malformed,False)
    handler = partial(SimpleHTTPRequestHandler,directory="public")
    with ThreadingHTTPServer(("127.0.0.1",0),handler) as server, sync_playwright() as p:
        Thread(target=server.serve_forever,daemon=True).start()
        browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page()
        errors = []
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.set_default_timeout(5000)
        # Only the picker callback is simulated. Chromium owns the disposable file.
        page.add_init_script("""window.showSaveFilePicker=async()=>{
            throw new DOMException("cancel","AbortError");
        }""")
        page.goto(f"http://127.0.0.1:{server.server_port}")
        page.wait_for_function("!document.querySelector('#config').disabled")
        page.set_input_files("#config", {"name":"bad","mimeType":"text/plain","buffer":b"K40"})
        page.get_by_text("Expected one uppercase",exact=False).wait_for()
        page.set_input_files("#config",config)
        page.get_by_text(re.compile(r"K · Live · 0/0 · Beat [1-9]")).wait_for()
        page.keyboard.press("j")
        page.keyboard.down("k")
        page.get_by_text("Live · 1/0",exact=False).wait_for()
        page.click("h1")
        page.keyboard.up("k")
        page.get_by_text("Paused · 1/1 · Beat 0",exact=False).wait_for()
        page.wait_for_timeout(350)
        assert "Paused · 1/1 · Beat 0" in page.inner_text("#live")
        page.click("canvas")
        page.keyboard.press("k")
        page.get_by_text("Live · 2/2",exact=False).wait_for()
        with page.expect_download() as download:
            page.click("#download")
        download.value.save_as(web)
        validate(web.read_bytes())
        replay(web)
        page.click("#save")
        page.get_by_text("Cancelled",exact=True).wait_for()
        page.evaluate("""async()=>{
            const root=await navigator.storage.getDirectory();
            window.selected=await root.getFileHandle("probe.bsic",{create:true});
            window.showSaveFilePicker=async()=>selected;
        }""")
        page.click("#save")
        page.get_by_text("Saved",exact=True).wait_for()
        saved = page.evaluate("async()=>Array.from(new Uint8Array(await (await selected.getFile()).arrayBuffer()))")
        assert bytes(saved) == web.read_bytes()
        page.set_input_files("#replay",native)
        page.get_by_text("Replay 2/2",exact=True).wait_for()
        page.set_input_files("#replay",malformed)
        page.get_by_text("Invalid session or key mismatch").wait_for()
        assert "Paused · 2/2" in page.inner_text("#live")
        page.click("#stop")
        page.get_by_text("Stopped").wait_for()
        # Load a new instance without a picker and keep the download fallback.
        page.evaluate("delete window.showSaveFilePicker")
        page.add_init_script("Object.defineProperty(window,'showSaveFilePicker',{value:undefined})")
        page.reload()
        page.wait_for_function("!document.querySelector('#config').disabled")
        page.set_input_files("#config",config)
        page.wait_for_function("!document.querySelector('#download').disabled")
        assert page.is_disabled("#save")
        page.click("#stop")
        verify_timing(page,trace)
        page.add_init_script("URL.createObjectURL=undefined")
        page.reload()
        page.wait_for_function("!document.querySelector('#config').disabled")
        page.set_input_files("#config",remap)
        page.get_by_text("In memory only",exact=False).wait_for()
        assert page.is_disabled("#save") and page.is_disabled("#download")
        page.keyboard.press("k")
        page.keyboard.press("j")
        page.get_by_text("J · Live · 1/1",exact=False).wait_for()
        page.click("#stop")
        page.add_init_script("window.FileReader=undefined")
        page.reload()
        page.get_by_text("Local file reads unavailable").wait_for()
        assert page.is_disabled("#config")
        page.click("#start")
        page.keyboard.press("k")
        page.get_by_text("K · Live · 1/1",exact=False).wait_for()
        assert page.is_disabled("#replay")
        page.click("#stop")
        assert not errors,errors
        mobile(browser,f"http://127.0.0.1:{server.server_port}",folder/"mobile.bsic")
        browser.close()
        server.shutdown()
    print("SDL and Chromium live, pause, resume, checked exports and both replay directions passed")
