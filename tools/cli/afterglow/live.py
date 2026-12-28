"""Record one focused, opt-in Afterglow take and check it against both hosts."""
import argparse
import base64
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from threading import Thread
import time

from playwright.sync_api import Error as BrowserError, sync_playwright

import tape
from record import sha, write
from tape import require

HERE = Path(__file__).resolve().parent
PLATFORM = HERE.parents[2] / "backends"
READY = "Afterglow | Enter to record | Escape to cancel"
ACTIVE = "Afterglow | Space to jump | Enter to stop"
FULL = "Afterglow | Take full | Enter to save"
LIMIT = 2_000_000_000


class Take:
    def __init__(self):
        self.start = self.stop = None
        self.enter = self.space = False
        self.events = []
        self.last = 0

    def tick(self, stamp):
        return 0 if self.start is None else min(120, (stamp-self.start)*60//1_000_000_000)

    def event(self, kind, code, stamp):
        if self.stop is not None:
            return
        if kind == 7 or (kind == 1 and code == 41):
            raise ValueError("cancelled")
        if kind == 4:
            require(self.start is None, "cancelled on focus loss")
            self.enter = self.space = False
            return
        if kind not in (1, 2) or code not in (40, 44):
            return
        require(stamp >= self.last, "nonmonotonic event timestamp")
        self.last = stamp
        held = kind == 1
        if code == 40:
            pressed = held and not self.enter
            self.enter = held
            if not pressed:
                return
            if self.start is None:
                require(not self.space, "release Space before starting")
                self.start = stamp
                return
            self.stop = min(self.start+LIMIT, stamp)
            if not self.space:
                return
            held = False  # Release on early stop. The remaining samples stay neutral.
        if self.space == held:
            return
        self.space = held
        if self.start is None or self.tick(stamp) >= 120:
            return
        tick = self.tick(stamp)
        require(not self.events or tick > self.events[-1]["tick"], "unsupported same-tick transitions")
        require(len(self.events) < 32, "too many input transitions")
        self.events.append(dict(tick=tick, space=held))

    def data(self):
        return dict(format=tape.FORMAT, events=self.events, frames=[12, 44, 84, 119])


def drive(poll, draw):
    take = Take()
    deadline = time.monotonic()+120
    previous = None
    while time.monotonic() < deadline:
        actions, now = poll()
        for event in actions:
            take.event(*event)
        position = take.tick(take.stop if take.stop is not None else now)
        title = READY if take.start is None else FULL if position >= 120 else ACTIVE
        current = (title, position, len(take.events))
        if current != previous:
            changed = previous is None or previous[2] != current[2]
            draw(title, min(position, 119), tape.expand(take.data()) if changed else None)
            previous = current
        if take.stop is not None:
            return take
        time.sleep(.008)
    raise ValueError("recording timed out")


def native(tmp):
    source = PLATFORM / "platform-native"
    lib = tmp / "preview.so"
    subprocess.run(["clang", "-std=c23", "-shared", "-fPIC", "-O2", "-I", source, "-I", tmp,
                    HERE / "preview.c", source / "window.c", "-lSDL2", tmp / "libtrace.so",
                    "-o", lib], check=True, timeout=45)
    host = c.CDLL(str(lib))
    host.bs_window_now_ns.restype = host.bs_window_poll.restype = c.c_uint64
    host.motion_data.restype = host.impact_data.restype = c.c_void_p
    window = host.bs_window_create(600, 180, 0)
    require(window, "SDL window creation failed")
    words = (c.c_int32 * 5)()

    def poll():
        messages = []
        for _ in range(512):
            stamp = host.bs_window_poll(window, words, 5)
            if not stamp:
                break
            if words[0] in (4, 7) or (words[0] in (1, 2) and words[1] in (40, 41, 44)):
                messages.append((words[0], words[1], stamp-1))
        else:
            raise ValueError("input overflow")
        return messages, host.bs_window_now_ns()

    def draw(title, tick, keys):
        status = host.preview(window, bytes(keys) if keys is not None else None, tick, int(keys is not None))
        require(status == 1, "unsupported motion" if status < 0 else "preview unavailable")
        require(host.bs_window_title(window, title.encode(), len(title)), "window title failed")

    try:
        take = drive(poll, draw)
        return take, (c.string_at(host.motion_data(), 5760), c.string_at(host.impact_data(), 38400))
    finally:
        host.bs_window_close(window)


def web(tmp):
    site = tmp / "web"
    shutil.copyfile(PLATFORM / "platform-web/host.js", site / "host.js")
    js = site / "studio.js"
    code = js.read_text().replace('if(+$("jump").value<120) tape[+$("jump").value]=1;',
                                  "tape.set(window.heldKeys);")
    code = code.replace("window.studio={", """window.studio={simulate,
        raw:()=>[bytes(rows,5760),bytes(pcm,38400)].map(a=>btoa(String.fromCharCode(...a))),""")
    js.write_text(code)
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=site)) as server, \
            sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            client = pw.chromium.launch(headless=False,
                executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
                args=["--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
                      "--use-angle=vulkan", "--enable-unsafe-swiftshader"])
            page = client.new_page()
            page.add_init_script("window.heldKeys=Array(120).fill(0)")
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            page.wait_for_function("!!window.studio")
            page.evaluate("""async () => {
              const {attach,Kind}=await import('./host.js');
              document.querySelectorAll('nav,section,footer').forEach(e=>e.style.display='none');
              document.querySelectorAll('button,input,select').forEach(e=>e.disabled=true);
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
                if (["Space","Enter","Escape"].includes(e.code)) keyNs=Math.round(e.timeStamp*1e6);
              },{capture:true});
              const detach=attach(canvas, m=>{
                if (![Kind.Down,Kind.Up,Kind.Blur].includes(m.kind)) return;
                if (queue.length===128) { overflow=true; return; }
                queue.push([m.kind,m.a,m.kind===Kind.Blur ? Number(m.t_ns) : keyNs]);
              },null,{manageSize:false,keyCodes:['Space','Enter','Escape']});
              window.pollTake=()=>overflow ? null : [queue.splice(0),Number(detach.nowNs())];
              canvas.focus();
            }""")

            def poll():
                result = page.evaluate("pollTake()")
                require(result is not None, "input overflow")
                return result

            def draw(title, tick, keys):
                page.evaluate("""async ([title,tick,keys])=>{
                  await studio.wait();
                  if(keys){ window.heldKeys=keys; studio.simulate(); }
                  studio.draw(tick);
                  document.querySelector('#state').value=document.title=title;
                }""", [title, tick, None if keys is None else list(keys)])

            take = drive(poll, draw)
            raw = tuple(base64.b64decode(v, validate=True) for v in page.evaluate("studio.raw()"))
            page.evaluate("studio.close()")
            client.close()
            return take, raw
        finally:
            server.shutdown()


def capture(app, dest, host):
    require(not dest.exists() and not dest.is_symlink(), "choose a new result directory")
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        gpu = Path(os.environ["WGPU_HOME"]).resolve()
        build = tape.stage(app, tmp, gpu)
        take, raw = native(tmp) if host == "native" else web(tmp)
        write(tmp / "live.json", take.data())
        result = tmp / "result"
        info = tape.run(app, result, tmp / "live.json", False)
        receipt = json.loads((result / "receipt.json").read_bytes())
        require(build == receipt["build"], "installed build changed during recording")
        for name, data in zip(("motion.bin", "impact.f32"), raw, strict=True):
            require(data == (result / name).read_bytes(), f"live output differs in {name}")
        summary = dict(format="afterglow.live.1", origin=host, rate_hz=60, transitions=len(take.events),
                       stop_tick=take.tick(take.stop), receipt_sha256=sha(result / "receipt.json"),
                       verified_live_buffers=True, landing=info["landing"])
        write(result / "live.json", summary)
        shutil.copytree(result, dest)
        return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studio", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--host", required=True, choices=("native", "browser"))
    args = parser.parse_args()
    try:
        print(json.dumps(capture(args.studio.resolve(), args.output.absolute(), args.host)))
    except (KeyError, ValueError, OSError, BrowserError, subprocess.SubprocessError) as error:
        parser.exit(1, str(error) + "\n")
