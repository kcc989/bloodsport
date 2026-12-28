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
import actions
from activation import activation
from record import sha, write
from tape import require

HERE = Path(__file__).resolve().parent
PLATFORM = HERE.parents[2] / "backends"
READY = "Afterglow | Enter to record | Escape to cancel"
FULL = "Afterglow | Take full | Enter to save"
DEFAULT = {"jump": "Space", "mark": "ArrowRight"}


def controls(bindings):
    mapping = actions.Map("afterglow.controls.1", bindings)
    require(mapping.names == ["jump", "mark"], "expected jump and mark actions")
    return mapping


def project(mapping, data):
    events = mapping.validate(data)
    jumps = [dict(tick=e["tick"], space=e["held"]) for e in events if e["action"] == "jump"]
    marks = [e["tick"] for e in events if e["action"] == "mark" and e["held"]]
    result = dict(format=tape.FORMAT, events=jumps, frames=marks or [12, 44, 84, 119])
    tape.expand(result)
    return result


def drive(mapping, poll, draw, verify=None):
    take = actions.Recorder(mapping)
    labels = {name: key for key, code in actions.CODES.items() if (name := mapping.codes.get(code))}
    active = f"Afterglow | {labels['jump']} to jump | {labels['mark']} to mark | Enter to stop"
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
        title = READY if take.start is None else FULL if position >= 120 else active
        current = (title, position, len(take.events))
        if current != previous:
            changed = previous is None or previous[2] != current[2]
            draw(title, min(position, 119), tape.expand(project(mapping, take.record())) if changed else None)
            previous = current
        if take.stop is not None:
            return take
        time.sleep(.008)
    raise ValueError("recording timed out")


def native(tmp, mapping):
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

    def draw(title, tick, keys):
        status = host.preview(window, bytes(keys) if keys is not None else None, tick, int(keys is not None))
        require(status == 1, "unsupported motion" if status < 0 else "preview unavailable")
        require(host.bs_window_title(window, title.encode(), len(title)), "window title failed")

    try:
        take = drive(mapping, poll, draw)
        return take, (c.string_at(host.motion_data(), 5760), c.string_at(host.impact_data(), 38400))
    finally:
        host.bs_window_close(window)


def web(tmp, mapping):
    site = tmp / "web"
    shutil.copyfile(PLATFORM / "platform-web/host.js", site / "host.js")
    js = site / "studio.js"
    code = js.read_text().replace('if(+$("jump").value<120) tape[+$("jump").value]=1;',
                                  "tape.set(window.heldKeys);")
    code = code.replace("window.studio={", """window.studio={simulate,
        raw:()=>[bytes(rows,5760),bytes(pcm,38400)].map(a=>btoa(String.fromCharCode(...a))),""")
    js.write_text(code)
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=site)) as server, \
            activation() as (token, verify), sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            client = pw.chromium.launch(headless=False,
                executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
                args=["--class=" + token, "--ozone-platform=x11", "--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
                      "--use-angle=vulkan", "--enable-unsafe-swiftshader"])
            page = client.new_page()
            page.add_init_script("window.heldKeys=Array(120).fill(0)")
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            page.wait_for_function("!!window.studio")
            # Attach after navigation so real X11 transfers can reach Chromium.
            session = page.context.new_cdp_session(page)
            session.send("Emulation.setFocusEmulationEnabled", {"enabled": False})
            page.evaluate("""async keyCodes => {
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

            def draw(title, tick, keys):
                page.evaluate("""async ([title,tick,keys])=>{
                  await studio.wait();
                  if(keys){ window.heldKeys=keys; studio.simulate(); }
                  studio.draw(tick);
                  document.querySelector('#state').value=document.title=title;
                }""", [title, tick, None if keys is None else list(keys)])

            take = drive(mapping, poll, draw, verify)
            raw = tuple(base64.b64decode(v, validate=True) for v in page.evaluate("studio.raw()"))
            page.evaluate("studio.close()")
            client.close()
            return take, raw
        finally:
            server.shutdown()


def capture(app, dest, host, mapping):
    require(not dest.exists() and not dest.is_symlink(), "choose a new result directory")
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        gpu = Path(os.environ["WGPU_HOME"]).resolve()
        build = tape.stage(app, tmp, gpu)
        take, raw = native(tmp, mapping) if host == "native" else web(tmp, mapping)
        write(tmp / "live.json", project(mapping, take.record()))
        result = tmp / "result"
        info = tape.run(app, result, tmp / "live.json", False)
        receipt = json.loads((result / "receipt.json").read_bytes())
        require(build == receipt["build"], "installed build changed during recording")
        for name, data in zip(("motion.bin", "impact.f32"), raw, strict=True):
            require(data == (result / name).read_bytes(), f"live output differs in {name}")
        write(result / "actions.json", take.record())
        summary = dict(actions_sha256=sha(result / "actions.json"), format="afterglow.live.2",
                       origin=host, rate_hz=mapping.rate, transitions=len(take.events),
                       stop_tick=take.tick(take.stop), receipt_sha256=sha(result / "receipt.json"),
                       verified_live_buffers=True, landing=info["landing"])
        write(result / "live.json", summary)
        shutil.copytree(result, dest)
        return summary


def replay(app, dest, source, mapping):
    summary = tape.read(source / "live.json", 1024)
    data = tape.read(source / "actions.json", 16384)
    receipt = tape.read(source / "receipt.json", 16384)
    require(type(summary) is dict and type(receipt) is dict and summary.keys() == {
                "format", "actions_sha256", "origin", "rate_hz", "transitions", "stop_tick",
                "receipt_sha256", "verified_live_buffers", "landing"}
            and summary["format"] == "afterglow.live.2" and summary["origin"] in ("native", "browser")
            and summary["verified_live_buffers"] is True
            and all(type(summary[k]) is int for k in ("rate_hz", "stop_tick", "transitions", "landing"))
            and summary["rate_hz"] == mapping.rate and summary["landing"] == receipt.get("landing")
            and 0 <= summary["stop_tick"] <= mapping.ticks
            and summary["actions_sha256"] == sha(source / "actions.json")
            and summary["receipt_sha256"] == sha(source / "receipt.json"), "stale live capture")
    expected = project(mapping, data)
    require(summary["transitions"] == len(data["events"])
            and all(e["tick"] <= summary["stop_tick"] for e in data["events"])
            and (summary["stop_tick"] == mapping.ticks or
                 all(sum(e["action"] == name for e in data["events"]) % 2 == 0 for name in mapping.names)),
            "invalid action stop boundary")
    require(expected == tape.read(source / "tape.json", 8192), "recorded actions differ from tape")
    return tape.run(app, dest, source, True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studio", type=Path)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--host", choices=("native", "browser"))
    mode.add_argument("--replay", type=Path)
    parser.add_argument("--bindings", type=Path)
    args = parser.parse_args()
    try:
        mapping = controls(tape.read(args.bindings, 1024) if args.bindings else DEFAULT)
        run = replay if args.replay else capture
        print(json.dumps(run(args.studio.resolve(), args.output.absolute(), args.replay or args.host, mapping)))
    except (KeyError, ValueError, OSError, BrowserError, subprocess.SubprocessError) as error:
        parser.exit(1, str(error) + "\n")
