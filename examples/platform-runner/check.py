"""Private Xvfb only. Exercise the shipped executables and browser controls."""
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


def native(mixed=False, contexts=False):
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
        suffix = " Sequence" if contexts else ""
        n, s = wait("North 0"+suffix), wait("South 0"+suffix)
        focus(n)
        if contexts:
            key(ord("a"))
            key(ord("b"),(1,))
            wait("North 1 Sequence")
            key(0xff52)  # Up
            wait("North 1 Chord")
            key(ord("b"),(0,))
            time.sleep(.06)  # Separate X11 up/down timestamps from autorepeat.
            key(ord("b"),(1,))
            key(ord("a"))
            key(ord("b"),(0,))
            wait("North 2 Chord")
        else:
            key(32)
            key(ord("a"))
            assert wait("North 0" if mixed else "North 1")==n
        key(0xff1b)
        time.sleep(.12)
        assert hex(n)+' "North' not in sp.check_output(["xwininfo","-root","-tree"],text=True)
        focus(s)
        if contexts:
            key(ord("b"))
            key(ord("a"))
        elif mixed:
            x.XWarpPointer(d,0,s,0,0,0,0,80,80)
            for down in (1,0):
                xt.XTestFakeButtonEvent(d,1,down,0)
            x.XSync(d,0)
            time.sleep(.1)
            assert wait("South 0")==s
        else:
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


def verify_exports(page,recording,raw):
    # Browser download and native CLI normalize only timestamps, never event order.
    assert struct.unpack_from("<Q",recording,16)[0]==0
    target=Path.cwd()/"saved.bsir"
    sp.run(["./save",target],input=raw,check=True)
    saved=target.read_bytes()
    assert len(saved)==len(raw) and replay(saved)==replay(raw)
    first=struct.unpack_from("<Q",raw,16)[0]
    for i in range(16,len(raw),32):
        assert struct.unpack_from("<Q",saved,i)[0]==struct.unpack_from("<Q",raw,i)[0]-first
        assert saved[i+8:i+32]==raw[i+8:i+32]
    for path,data in [(target,recording),("relative.bsir",raw),(target.with_name("bad"),raw[:-1])]:
        rejected=sp.run(["./save",path],input=data,capture_output=True)
        assert rejected.returncode!=0
        if path==target:
            assert b"Destination unchanged" in rejected.stderr
    assert target.read_bytes()==saved and not Path("relative.bsir").exists() and not Path("bad").exists()
    duplicate=target.with_name("again.bsir")
    sp.run(["./save",duplicate],input=recording,check=True)
    assert duplicate.read_bytes()==recording

    # The explicit replace route only accepts an existing valid recording.
    missing=target.with_name("missing.bsir")
    bad=target.with_name("unrelated.bsir")
    bad.write_bytes(b"unrelated")
    for path in (missing,bad):
        assert sp.run(["./save","--replace",path],input=recording,capture_output=True).returncode!=0
    assert not missing.exists() and bad.read_bytes()==b"unrelated"
    old=target.open("rb")
    sp.run(["./save","--replace",target],input=recording,check=True)
    assert old.read()==saved
    old.close()
    assert target.read_bytes()==recording and replay(target.read_bytes())==replay(recording)
    assert not list(Path.cwd().glob(".bs-stage-*"))

    # A test-only picker supplies a real file handle from the disposable Chromium
    # context. The production adapter never chooses a directory on its own.
    page.evaluate("""async()=>{
      const root=await navigator.storage.getDirectory();
      window.fixture=await root.getFileHandle("test.bsir",{create:true});
      window.picks=0;
      Object.defineProperty(window,"showSaveFilePicker",{configurable:true,writable:true,
          value:async()=>{picks++; return fixture}});
      document.querySelector("#picker").disabled=false;
    }""")
    page.evaluate("document.querySelector('#picker').click()")
    page.get_by_text("Permission denied",exact=True).wait_for()
    assert page.evaluate("picks")==0
    page.click("#picker")
    page.wait_for_function("document.querySelector('#exportStatus').textContent.startsWith('Saved ')")
    contents=page.evaluate("async()=>Array.from(new Uint8Array(await (await fixture.getFile()).arrayBuffer()))")
    assert bytes(contents)==recording
    page.evaluate("""()=>{
      window.showOpenFilePicker=async()=>[fixture];
      window.stage=async bytes=>{
        const w=await fixture.createWritable();
        await w.write(new Uint8Array(bytes));
        await w.close();
      };
      window.currentBytes=async()=>Array.from(new Uint8Array(await (await fixture.getFile()).arrayBuffer()));
      document.querySelector("#existing").disabled=false;
    }""")
    def choose():
        page.click("#existing")
        page.wait_for_function("!document.querySelector('#replace').disabled")

    page.evaluate("stage([1,2,3])")
    page.click("#existing")
    page.get_by_text("Select an existing .bsir recording.",exact=True).wait_for()
    assert page.evaluate("currentBytes()")==[1,2,3]
    page.evaluate("payload=>stage(payload)",list(saved))
    choose()
    page.click("#cancelSave")
    page.get_by_text("Selection discarded",exact=True).wait_for()
    assert bytes(page.evaluate("currentBytes()"))==saved
    choose()
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide',{persisted:true}))")
    assert page.locator("#replace").is_disabled()
    page.click("#existing")
    page.get_by_text("Permission denied",exact=True).wait_for()
    assert bytes(page.evaluate("currentBytes()"))==saved
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true}))")
    choose()
    page.evaluate("document.dispatchEvent(new Event('freeze'))")
    assert page.locator("#replace").is_disabled()
    page.evaluate("document.dispatchEvent(new Event('resume'))")
    choose()
    page.evaluate("stage([9,8,7])")
    page.click("#replace")
    page.get_by_text("File changed. Select it again.",exact=True).wait_for()
    assert page.evaluate("currentBytes()")==[9,8,7]
    page.evaluate("payload=>stage(payload)",list(saved))
    choose()
    page.evaluate("document.querySelector('#replace').click()")
    page.get_by_text("Permission denied",exact=True).wait_for()
    assert bytes(page.evaluate("currentBytes()"))==saved
    choose()
    page.click("#replace")
    page.wait_for_function("document.querySelector('#exportStatus').textContent.startsWith('Saved ')")
    replaced=bytes(page.evaluate("currentBytes()"))
    assert replaced==recording and replay(replaced)==replay(recording)
    print("Replacement: native old reader, Chromium stream, invalid selection, conflict and cancel passed")
    page.evaluate("""()=>{window.showSaveFilePicker=async()=>{throw new DOMException('Denied','NotAllowedError')}}""")
    page.click("#picker")
    page.get_by_text("Permission denied",exact=True).wait_for()
    page.evaluate("""()=>{window.showSaveFilePicker=()=>new Promise(r=>window.completePick=r)}""")
    page.click("#picker")
    page.click("#cancelSave")
    page.evaluate("completePick(fixture)")
    page.get_by_text("Save cancelled",exact=True).wait_for()
    page.evaluate("""async()=>{
      const {attachExports}=await import("./host.js");
      const adapter=attachExports();
      window.results=[];
      window.showSaveFilePicker=async()=>({createWritable:async()=>({
        write:async()=>{adapter.close()},close:async()=>results.push("commit"),
        abort:async()=>results.push("abort")
      })});
      document.querySelector("#picker").onclick=async e=>{
        results.push(adapter.download(e,"../bad",new Uint8Array()));
        results.push(adapter.download(e,"too-big",new Uint8Array(16777217)));
        const task=adapter.saveAs(e,"data",new Uint8Array([1]));
        results.push(adapter.download(e,"busy",new Uint8Array()));
        results.push(await task);
      };
    }""")
    page.click("#picker")
    page.wait_for_function("results.join(',')==='-2,-9,-7,abort,-5'")
    print("Save: real download, browser file stream, permissions, cancellation, cleanup and native parity passed")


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
    with page.expect_file_chooser() as selection:
        page.click("#load")
    selection.value.set_files("keys.bsip")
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
    page.reload()
    page.wait_for_selector("canvas[data-score='0']")
    page.click("#pad")
    profile=save("#save","controls.bsip")
    assert len(profile)==104 and profile==sp.check_output(["./replay"],input=b"\x02")
    page.click("#apply")
    page.set_input_files("#load","controls.bsip")
    page.get_by_text("Focus a panel and press Start",exact=True).wait_for()
    invalid=bytearray(profile)
    invalid[88]=2  # valid SDK slot, invalid application slot
    Path("invalid.bsip").write_bytes(invalid)
    page.set_input_files("#load","invalid.bsip")
    page.get_by_text("Invalid or oversized",exact=False).first.wait_for()
    assert save("#save","kept.bsip")==profile
    page.evaluate("""()=>{
        window.pads=[3,7].map(index=>({index,id:'virtual'+index,mapping:'standard',
            connected:true,axes:[0,0,0,0],buttons:Array.from({length:17},()=>({pressed:false}))}));
        Object.defineProperty(navigator,'getGamepads',{configurable:true,
            value:()=>{throw new DOMException('denied','SecurityError')}});
    }""")
    north.click()
    page.get_by_text("Controller access denied",exact=True).wait_for()
    page.evaluate("Object.defineProperty(navigator,'getGamepads',{value:()=>pads})")
    page.get_by_text("2 visible",exact=False).first.wait_for()

    def sample(change):
        page.evaluate("async()=>{"+change+";await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))}")

    def claim(i):
        sample(f"pads[{i}].buttons[9].pressed=true")
        sample(f"pads[{i}].buttons[9].pressed=false")

    claim(0)
    sample("pads[1].axes[0]=1; pads[0].axes[0]=18431/32767")
    assert north.get_attribute("data-score")=="0"
    sample("pads[0].axes[0]=18432/32767; pads[1].axes[0]=0")
    assert north.get_attribute("data-score")=="1"
    claim(1)
    sample("pads[1].axes[0]=1")
    assert north.get_attribute("data-score")=="2"
    south.click()
    claim(1)
    south.hover()
    page.mouse.down()
    sample("pads[1].buttons[0].pressed=true")
    assert south.get_attribute("data-score")=="1"
    sample("pads[1].connected=false")
    sample("pads[1].connected=true")
    assert south.get_attribute("data-score")=="1"
    page.evaluate("Object.defineProperty(navigator,'getGamepads',{value:undefined})")
    page.get_by_text("Controller API unavailable",exact=True).wait_for()
    page.mouse.up()
    padlog=save("#log","browser-pad.bsir")
    assert replay(padlog)=="North 2 South 1"
    pointer=native(mixed=True)
    assert replay(pointer)=="North 0 South 0"
    assert [(src,kind,a) for t,dev,src,kind,a,b in struct.iter_unpack("<QQIIii",pointer[16:])
            if kind in (9,10)]==[(2,9,1),(2,10,1)]
    trace=sp.check_output(["./controller"],env={**os.environ,"SDL_VIDEODRIVER":"x11"},text=True)
    records=[struct.pack("<QQIIii",*map(int,line.split())) for line in trace.splitlines()]
    log=struct.pack("<4sIII",b"BSIR",65536,len(records),0)+b"".join(records)
    assert replay(log)=="North 2 South 1"
    Path("native-pad.bsir").write_bytes(log)
    page.set_input_files("#inspect","native-pad.bsir")
    page.get_by_text("North 2 South 1",exact=True).wait_for()
    print("SDL virtual pads and Chromium Gamepad fixture: claim, cutoff, chord, reconnect, replay passed")
    verify_exports(page,padlog,pointer)
    page.reload()
    page.wait_for_selector("canvas[data-score='0']")
    for i,value in enumerate(["4","5"],1):
        page.locator("select").nth(i).select_option(value)
    page.click("#context")
    profile=save("#save","context.bsip")
    assert len(profile)==188 and profile==sp.check_output(["./replay"],input=b"\x03")
    page.click("#apply")
    page.set_input_files("#load","context.bsip")
    page.get_by_text("Focus a panel and press Start",exact=True).wait_for()
    north.click()
    page.keyboard.press("a")
    page.keyboard.down("b")
    assert north.get_attribute("data-held")=="1"
    page.keyboard.press("ArrowUp")
    assert north.get_attribute("data-context")=="2" and north.get_attribute("data-held")=="0"
    page.keyboard.up("b")
    page.keyboard.down("b")
    page.keyboard.press("a")
    page.keyboard.up("b")
    assert north.get_attribute("data-score")=="2"
    live=save("#log","context.bsir")
    expected="2 2 2 0\n0 1 0 0"
    def parity(name,data,outcome):
        assert replay(data)==outcome,(name,replay(data))
        Path(name).write_bytes(data)
        page.set_input_files("#inspect",name)
        page.get_by_text(outcome.replace("\n"," / "),exact=True).wait_for(timeout=4000)
    parity("from-web.bsir",live,expected)
    parity("from-sdl.bsir",native(contexts=True),expected)
    # Start, A then B, global axis held over a context switch, noise and release.
    # A tied second-source sequence must not share state with the first.
    events=[(1,15,9,0),(1,1,4,0),(1,2,4,0),(1,1,5,0),(1,14,0,18432),
            (1,1,82,0),(1,14,0,18431),(1,14,0,11264),(1,2,5,0),(1,14,0,11263),
            (1,14,0,18432),(1,18,0,0),(2,1,4,0),(2,1,5,0)]
    tied=struct.pack("<4sIII",b"BSIR",65536,len(events),0)+b"".join(
        struct.pack("<QQIIii",5,7 if tag>=14 else 0,src,tag,a,b) for src,tag,a,b in events)
    parity("tied.bsir",tied,"2 2 2 0\n1 1 0 1")
    parity("virtual.bsir",log,"2 1 2 0\n0 1 0 0")
    malformed=bytearray(profile)
    malformed[-8:-4]=struct.pack("<i",-100)
    Path("bad-context.bsip").write_bytes(malformed)
    page.set_input_files("#load","bad-context.bsip")
    page.get_by_text("Invalid or oversized",exact=False).first.wait_for()
    assert save("#save","unchanged.bsip")==profile
    print("Sequence, chord switch, tied pad aliases, hysteresis and exact CLI/WASM parity passed")
    assert not errors,errors
    browser.close()
server.shutdown()
print("Two hosts: identical ABC profile, live focus, pacing, close one, BSIR both directions passed")
