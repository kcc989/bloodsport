"""Record one focused, opt-in Afterglow take and check it against both hosts."""
import argparse
import base64
import ctypes as c
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from playwright.sync_api import Error as BrowserError

import tape
from record import sha, write
from tape import require

HERE = Path(__file__).resolve().parent
sys.path.insert(1, str(HERE.parent))
from recording import actions, surfaces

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
    labels = {name: key for key, code in actions.CODES.items() if (name := mapping.codes.get(code))}
    active = f"Afterglow | {labels['jump']} to jump | {labels['mark']} to mark | Enter to stop"

    def preview(title, tick, data):
        draw(title, tick, tape.expand(project(mapping, data)) if data is not None else None)

    return surfaces.drive(mapping, poll, preview, (READY, active, FULL), verify)


def native(tmp, mapping):
    with surfaces.sdl(tmp, mapping, HERE/"preview.c", (600, 180), [tmp/"libtrace.so"]) as window:
        host, ident, poll, set_title = window
        host.motion_data.restype = host.impact_data.restype = c.c_void_p

        def draw(title, tick, keys):
            status = host.preview(ident, bytes(keys) if keys is not None else None, tick, int(keys is not None))
            require(status == 1, "unsupported motion" if status < 0 else "preview unavailable")
            set_title(title)

        take = drive(mapping, poll, draw)
        return take, (c.string_at(host.motion_data(), 5760), c.string_at(host.impact_data(), 38400))


def web(tmp, mapping):
    site = tmp / "web"
    js = site / "studio.js"
    code = js.read_text().replace('if(+$("jump").value<120) tape[+$("jump").value]=1;',
                                  "tape.set(window.heldKeys);")
    code = code.replace("window.studio={", """window.studio={simulate,
        raw:()=>[bytes(rows,5760),bytes(pcm,38400)].map(a=>btoa(String.fromCharCode(...a))),""")
    js.write_text(code)

    def setup(page, url):
        page.add_init_script("window.heldKeys=Array(120).fill(0)")
        page.goto(url)
        page.wait_for_function("!!window.studio")
        page.evaluate("""() => {
          document.querySelectorAll('nav,section,footer').forEach(e=>e.style.display='none');
          document.querySelectorAll('button,input,select').forEach(e=>e.disabled=true);
        }""")

    with surfaces.chromium(site, mapping, setup, gpu=True) as (page, poll, verify):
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
        return take, raw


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
        (result / "actions.json").write_bytes(mapping.encode(take.record()))
        summary = dict(actions_sha256=sha(result / "actions.json"), format="afterglow.live.2",
                       origin=host, rate_hz=mapping.rate, transitions=len(take.events),
                       stop_tick=take.tick(take.stop), receipt_sha256=sha(result / "receipt.json"),
                       verified_live_buffers=True, landing=info["landing"])
        write(result / "live.json", summary)
        shutil.copytree(result, dest)
        return summary


def replay(app, dest, source, mapping):
    summary = tape.read(source / "live.json", 1024)
    data = mapping.read(source / "actions.json")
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
