"""Operate Night Rail through SDL or Chromium and verify the application replay."""
import argparse
import base64
import ctypes as c
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from PIL import Image
from playwright.sync_api import Error as BrowserError, sync_playwright

HERE = Path(__file__).resolve().parent
CLI = HERE.parent / "bloodsport"
sys.path.insert(0, str(HERE.parent))
import projects
from recording import actions, surfaces
from recording.actions import require

MAP = actions.Map("rail.panel.1", {"clear":"ArrowUp", "brake":"ArrowDown", "mark":"Space"}, 10, 40)
TITLES = ("Night Rail | Enter to record | Escape to cancel",
          "Night Rail | Up to clear | Down to brake | Space to mark | Enter to stop",
          "Night Rail | Take full | Enter to save")


def project(record):
    keys = bytearray(MAP.ticks)
    marks = []
    for event in MAP.validate(record):
        tick, held = event["tick"], event["held"]
        if event["action"] == "mark":
            if held:
                marks.append(tick)
            continue
        mask = 1 if event["action"] == "clear" else 2
        for i in range(tick, MAP.ticks):
            keys[i] = keys[i] | mask if held else keys[i] & ~mask
    require(len(marks) <= 6, "at most six marks")
    return keys, marks or [MAP.ticks-1]


def provenance(app):
    files = sorted(p for p in app.rglob("*") if p.is_file())
    sources = [[p.relative_to(app).as_posix(), sha(p)] for p in files]
    sources.append(["adapter", sha(HERE/"view.blood.in")])
    return dict(sources_sha256=hashlib.sha256(json.dumps(sources).encode()).hexdigest(),
                compiler=subprocess.check_output(["blood","--version"],text=True,timeout=10).strip())


def check_capture(replay):
    data = MAP.read(replay/"actions.json")
    _, marks = project(data)
    saved = read(replay/"receipt.json")
    require(type(saved) is dict and saved.get("format") == "rail.capture.1"
            and saved.get("ticks") == MAP.ticks and json.dumps(saved.get("marks")) == json.dumps(marks),
            "stale receipt")
    names = {"actions.json","inputs.json","trace.json",*(f"{tick}.png" for tick in marks)}
    require(saved.get("files") == {name: sha(replay/name) for name in names}, "corrupt capture")
    return data, saved


def build(app, tmp):
    work = projects.isolate(app, tmp)
    cfg = projects.registration(work)
    require(cfg["entry"] == "rail.main", "expected a trusted rail starter")
    palette = bytes.fromhex("".join(cfg["indexed_frame"]["palette"]))
    require(len(palette) == 33, "expected eleven RGB colors")
    # The stdio driver is built separately by the public CLI.
    (work / "app/main.blood").write_bytes((HERE / "view.blood.in").read_bytes())
    (work / "app/package.blood").write_text(
        'Package { name:"rail", caps:[], deps:[Dep{name:"bs_clock"}], ffi:Ffi{symbols:["rail_view"]} }\n')
    for name, flags in (("rail.so", []), ("rail.wasm", ["--target","wasm32-unknown-unknown"])):
        subprocess.run(["blood", "build", "rail", "--emit", "cdylib", *flags, "-o", tmp/name],
                       cwd=work, check=True, timeout=120, stdout=sys.stderr)
    return palette


def simulate(lib, keys):
    output = (c.c_uint8 * 5836)()
    require(lib.rail_view(bytes(keys), len(keys), output, len(output)) == 1, "rail view rejected inputs")
    return bytes(output)


def prepare(page, url, tmp, palette):
    if url:
        page.goto(url)
    else:
        page.set_content((HERE/"panel.html").read_text())
    page.evaluate("([wasm,palette])=>prepare(wasm,palette)",
                  [base64.b64encode((tmp/"rail.wasm").read_bytes()).decode(), list(palette)])


def browser_rows(page, keys):
    return [base64.b64decode(s, validate=True) for s in page.evaluate("railRows", list(keys))]


def run_window(poll, render, verify=None):
    keys = bytearray(MAP.ticks)

    def draw(title, tick, record):
        nonlocal keys
        if record is not None:
            keys, _ = project(record)
        render(title, keys[:tick+1])

    return surfaces.drive(MAP, poll, draw, TITLES, verify).record()


def interact(tmp, lib, palette, host):
    if host == "native":
        with surfaces.sdl(tmp, MAP, HERE/"panel.c", (648,324)) as (window, ident, poll, title):
            def draw(label, keys):
                row = simulate(lib, keys)
                require(window.panel(ident, row[4:], palette), "SDL presentation failed")
                title(label)
            return run_window(poll, draw), None
    site = tmp/"web"
    site.mkdir()
    shutil.copyfile(HERE/"panel.html", site/"index.html")
    with surfaces.chromium(site, MAP, lambda p,u: prepare(p,u,tmp,palette)) as (page, poll, verify):
        record = run_window(poll, lambda title, keys: page.evaluate("drawRail", [title,list(keys)]), verify)
        return record, browser_rows(page, project(record)[0])


def run(app, output, host, replay):
    require(not output.exists() and not output.is_symlink(), "choose a new output directory")
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        if replay:
            data, saved = check_capture(replay)
        # Freeze one source set for the CLI and both view builds.
        (tmp/"source").mkdir()
        app = projects.isolate(app, tmp/"source")
        identity = provenance(app)
        if replay:
            require(saved.get("build") == identity, "different sources or compiler")
        palette = build(app, tmp)
        lib = c.CDLL(str(tmp/"rail.so"))
        rows = None
        if not replay:
            data, rows = interact(tmp, lib, palette, host)
        keys, marks = project(data)
        if rows is None:
            with sync_playwright() as pw:
                client = pw.chromium.launch(executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"))
                page = client.new_page()
                prepare(page, None, tmp, palette)
                rows = browser_rows(page, keys)
                client.close()
        out = tmp/"result"
        out.mkdir()
        inputs = [dict(elapsed_ms=0 if k & 2 else 100, green=bool(k & 1)) for k in keys]
        (out/"actions.json").write_bytes(MAP.encode(data))
        write(out/"inputs.json", inputs)
        for command in (["run","--inputs","inputs.json","--record","trace.json"],
                        ["replay","trace.json","--from-tick","20"]):
            subprocess.run([sys.executable, CLI, *command, "--project", app, "--isolated"], cwd=out,
                           stdout=sys.stderr, timeout=120, check=True)
        trace = json.loads((out/"trace.json").read_bytes())
        require(trace["inputs"] == inputs, "CLI inputs changed")
        for tick, (row, item) in enumerate(zip(rows, trace["ticks"], strict=True)):
            values = {e["stream"]: e["value"] for e in item["streams"]}
            expected = bytes([values["train.block"],values["signal.waits"],values["train.returning"],
                              inputs[tick]["green"],*values["display.pixels"]])
            require(row == expected == simulate(lib, keys[:tick+1]), f"host mismatch at tick {tick}")
            if tick in marks:
                image = Image.frombytes("P", (108,54), row[4:])
                image.putpalette(palette)
                image.convert("RGB").resize((648,324),Image.Resampling.NEAREST).save(out/f"{tick}.png")
        receipt = dict(format="rail.capture.1", marks=marks, ticks=len(rows), build=identity,
                       files={p.name: sha(p) for p in out.iterdir()})
        if replay:
            require(json.dumps(receipt, sort_keys=True) == json.dumps(saved, sort_keys=True),
                    "replay differs from saved capture")
        write(out/"receipt.json", receipt)
        shutil.copytree(out, output)
        return dict(ticks=len(rows), marks=marks, verified_replay=bool(replay), trace=receipt["files"]["trace.json"])


def sha(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 2**21, "bad artifact")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2)+"\n")


def read(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 16384, "bad recording")
    return json.loads(path.read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--host", choices=("native","browser"))
    mode.add_argument("--replay", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.project.resolve(), args.output.absolute(), args.host, args.replay)))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, BrowserError) as error:
        parser.exit(1, str(error)+"\n")
