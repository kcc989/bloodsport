"""Focused recording helpers. Applications supply all rendering and action semantics."""
from contextlib import contextmanager
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread
import time

from . import actions
from .actions import require
from .activation import activation

ROOT = Path(__file__).resolve().parents[3]
PLATFORM = (ROOT / "sdk" if (ROOT / "recorder.json").is_file() else ROOT) / "backends"


def drive(mapping, poll, draw, titles, verify=None, *, on_progress=None):
    ready, active, full = titles
    take = actions.Recorder(mapping)
    deadline = time.monotonic()+120
    previous = None
    while time.monotonic() < deadline:
        messages, now, focused = poll()
        for event in messages:
            take.event(*event)
        if take.start is not None:
            require(focused, "cancelled on uncertain focus")
            if verify:
                verify()
        position = take.tick(take.stop if take.stop is not None else now)
        title = ready if take.start is None else full if position >= mapping.ticks else active
        current = (title, position, len(take.events))
        if current != previous:
            if on_progress and take.start is not None and take.stop is None:
                on_progress(position, take.record())
            changed = previous is None or previous[2] != current[2]
            draw(title, min(position, mapping.ticks-1), take.record() if changed else None)
            previous = current
        if take.stop is not None:
            return take
        time.sleep(.008)
    raise ValueError("recording timed out")


@contextmanager
def sdl(tmp, mapping, preview, size, libraries=()):
    source = PLATFORM / "platform-native"
    lib = tmp / "preview.so"
    subprocess.run(["clang", "-std=c23", "-shared", "-fPIC", "-O2", "-I", source, "-I", tmp,
                    *([preview] if preview else []), source / "window.c", "-lSDL2", *libraries,
                    "-o", lib], check=True, timeout=45)
    host = c.CDLL(str(lib))
    host.bs_window_now_ns.restype = host.bs_window_poll.restype = c.c_uint64
    window = host.bs_window_create(*size, 0)
    require(window, "SDL window creation failed")
    words = (c.c_int32 * 5)()
    metrics = (c.c_int32 * 12)()

    def poll():
        messages = []
        for _ in range(512):
            stamp = host.bs_window_poll(window, words, 5)
            if not stamp:
                break
            if words[0] in (4, 7) or (words[0] in (1, 2) and (words[1] in (40, 41) or words[1] in mapping.codes)):
                messages.append((words[0], words[1], stamp-1))
        else:
            raise ValueError("input overflow")
        focused = host.bs_window_metrics(window, metrics, 12) and metrics[9] and not host.bs_window_suspended(window)
        return messages, host.bs_window_now_ns(), focused

    def title(text):
        value = text.encode()
        require(host.bs_window_title(window, value, len(value)), "window title failed")

    try:
        yield host, window, poll, title
    finally:
        host.bs_window_close(window)


@contextmanager
def chromium(site, mapping, setup, gpu=False):
    from playwright.sync_api import sync_playwright
    shutil.copyfile(PLATFORM / "platform-web/host.js", site / "host.js")
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=site)) as server, \
            activation() as (token, verify), sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            client = pw.chromium.launch(headless=False,
                executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
                args=["--class=" + token, "--ozone-platform=x11"] + ([
                    "--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
                    "--use-angle=vulkan", "--enable-unsafe-swiftshader"] if gpu else []))
            page = client.new_page()
            setup(page, f"http://127.0.0.1:{server.server_port}/")
            # Attach after navigation so real X11 transfers can reach Chromium.
            session = page.context.new_cdp_session(page)
            session.send("Emulation.setFocusEmulationEnabled", {"enabled": False})
            page.evaluate("""async keyCodes => {
              const {attach,Kind}=await import('./host.js');
              const canvas=document.querySelector('canvas');
              canvas.tabIndex=0;
              const cancel=document.createElement("button");
              cancel.textContent="Cancel take";
              canvas.after(cancel);
              cancel.onclick=()=>queue.push([Kind.Down,41,Number(detach.nowNs())]);
              const queue=[];
              let overflow=false;
              // Preserve creation time even when software rendering stalls JS delivery.
              let keyNs=0;
              for (const type of ["keydown","keyup"]) canvas.addEventListener(type, e=>{
                if (keyCodes.includes(e.code)) keyNs=Math.round(e.timeStamp*1e6);
              },{capture:true});
              const detach=attach(canvas, m=>{
                if (![Kind.Down,Kind.Up,Kind.Blur].includes(m.kind)) return;
                if (queue.length===128) { overflow=true; return; }
                queue.push([m.kind,m.a,m.kind===Kind.Blur ? Number(m.t_ns) : keyNs]);
              },null,{manageSize:false,keyCodes});
              window.pollTake=()=>{
                const focused=detach.refreshFocus();
                return overflow ? null : [queue.splice(0),Number(detach.nowNs()),focused];
              };
              canvas.focus();
            }""", mapping.keys)

            def poll():
                result = page.evaluate("pollTake()")
                require(result is not None, "input overflow")
                return result

            yield page, poll, verify
            client.close()
        finally:
            server.shutdown()
