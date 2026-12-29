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
CLI = HERE.parent
sys.path.insert(0, str(CLI))
from recording import actions, surfaces, timelines
from recording.actions import require
from recording.observations import Observer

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
    require(type(saved) is dict and saved.get("format") in ("rail.capture.1","rail.capture.2","rail.capture.3")
            and saved.get("ticks") == MAP.ticks and json.dumps(saved.get("marks")) == json.dumps(marks),
            "stale receipt")
    names = {"actions.json","inputs.json","trace.json",*(f"{tick}.png" for tick in marks)}
    if saved["format"] != "rail.capture.1":
        require(saved.get("origin") in ("native","browser"),"unknown recorded host")
        names.add("observations.json")
        if saved["format"]=="rail.capture.3":
            names.add("timeline.json")
    require(saved.get("files") == {name: sha(replay/name) for name in names}, "corrupt capture")
    return data, saved


def isolate(app, target):
    """Copy the declared sources only. The isolated run of the commands checks the registration."""
    app = app.resolve(strict=True)
    names = json.loads((app/"bloodsport.json").read_bytes())["isolated_sources"]
    for name in ["bloodsport.json", *names]:
        source = app/name
        require(source.resolve() == source and source.is_file() and source.is_relative_to(app),
                f"only regular project files can be isolated: {name}")
        (target/name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target/name)
    return target


def build(app, tmp):
    work = isolate(app, tmp/"isolated")
    cfg = json.loads((work/"bloodsport.json").read_bytes())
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


def commands(tmp):
    """Copy the Blood commands, which build next to their sources. An installed recorder must stay unchanged."""
    root = tmp/"commands"
    shutil.copytree(CLI/"app", root/"tools/cli/app")
    shutil.copy(CLI/"bloodsport", root/"tools/cli/bloodsport")
    (root/"workspace.blood").write_text('Workspace { toolchain: "0.0.25", members: ["tools/cli/app"] }\n')
    return ["bash", root/"tools/cli/bloodsport"]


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


def observer():
    return Observer("rail.live.1", {"train.block":"integer","signal.waits":"integer",
                    "train.returning":"boolean","signal.green":"boolean"},
                    rate=MAP.rate,ticks=MAP.ticks,rgb=(108,54))


def sample(session, state, capture):
    session.sample(len(session), {"train.block":state[0],"signal.waits":state[1],
                   "train.returning":bool(state[2]),"signal.green":bool(state[3])}, capture=capture)


def run_window(poll, render, session, verify=None):
    keys = bytearray(MAP.ticks)

    def progress(completed, record):
        if session is None:
            return
        end = completed if completed == MAP.ticks else max(0, completed-1)
        require(end-len(session) <= 6, "preview overrun, retry with less host load")
        inputs, _ = project(record)
        for tick in range(len(session),end):
            state, pixels = render(TITLES[1],inputs[:tick+1],True)
            sample(session,state,lambda: pixels)

    def draw(title, tick, record):
        nonlocal keys
        if record is not None:
            keys, _ = project(record)
        if session is not None and title!=TITLES[0]:
            render(title,None,False)
        else:
            render(title,keys[:tick+1],False)

    return surfaces.drive(MAP,poll,draw,TITLES,verify,on_progress=progress).record()


def interact(tmp, lib, palette, host, session):
    if host == "native":
        with surfaces.sdl(tmp, MAP, HERE/"panel.c", (648,324)) as (window, ident, poll, title):
            def draw(label, keys, observe):
                if keys is None:
                    return title(label)
                row = simulate(lib, keys)
                frame = (c.c_uint8 * (108*54*3))() if observe else None
                require(window.panel(ident, row[4:], palette,frame), "SDL presentation failed")
                title(label)
                if observe:
                    return row[:4],bytes(frame)
            return run_window(poll, draw, session), None
    site = tmp/"web"
    site.mkdir()
    shutil.copyfile(HERE/"panel.html", site/"index.html")
    with surfaces.chromium(site, MAP, lambda p,u: prepare(p,u,tmp,palette)) as (page, poll, verify):
        def draw(label, keys, observe):
            if keys is None:
                return page.evaluate('t=>document.title=document.querySelector("#status").value=t',label)
            result = page.evaluate("drawRail", [label,list(keys),observe])
            if observe:
                state, pixels = result
                return state,base64.b64decode(pixels,validate=True)
        record = run_window(poll,draw,session,verify)
        return record, browser_rows(page, project(record)[0])


def run(app, output, host, replay, observe=False):
    require(not output.exists() and not output.is_symlink(), "choose a new output directory")
    require(not (observe and replay),"--observe requires a live host")
    live = observer() if observe else None
    report = None
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        if replay:
            data, saved = check_capture(replay)
            if saved["format"]!="rail.capture.1":
                host = saved["origin"]
                report = read(replay/"observations.json")
        # Freeze one source set for the CLI and both view builds.
        app = isolate(app, tmp/"source")
        identity = provenance(app)
        if replay:
            require(saved.get("build") == identity, "different sources or compiler")
        palette = build(app, tmp)
        lib = c.CDLL(str(tmp/"rail.so"))
        rows = None
        if not replay:
            data, rows = interact(tmp, lib, palette, host, live)
            if live is not None:
                require(len(live)>0,"record at least two completed steps")
                report = live.report(hashlib.sha256(MAP.encode(data)).hexdigest())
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
        cli = commands(tmp)
        for command in (["run","--inputs","inputs.json","--record","trace.json"],
                        ["replay","trace.json","--from-tick","20"]):
            subprocess.run([*cli, *command, "--project", app, "--isolated"], cwd=out,
                           stdout=sys.stderr, timeout=120, check=True)
        trace = json.loads((out/"trace.json").read_bytes())
        require(trace["inputs"] == inputs, "CLI inputs changed")
        rebuilt = observer()
        if report is not None:
            require(type(report) is dict and type(report.get("rows")) is list
                    and 1 <= len(report["rows"]) <= MAP.ticks,"invalid observation count")
        for tick, (row, item) in enumerate(zip(rows, trace["ticks"], strict=True)):
            values = {e["stream"]: e["value"] for e in item["streams"]}
            expected = bytes([values["train.block"],values["signal.waits"],values["train.returning"],
                              inputs[tick]["green"],*values["display.pixels"]])
            require(row == expected == simulate(lib, keys[:tick+1]), f"host mismatch at tick {tick}")
            logged = report is not None and tick < len(report["rows"])
            if logged or tick in marks:
                image = Image.frombytes("P", (108,54), row[4:])
                image.putpalette(palette)
                image = image.convert("RGB")
                if logged:
                    sample(rebuilt,expected,image.tobytes)
            if tick in marks:
                image.resize((648,324),Image.Resampling.NEAREST).save(out/f"{tick}.png")
        if report is not None:
            digest = sha(out/"actions.json")
            rebuilt.verify(report,digest)
            if not replay or saved["format"]=="rail.capture.3":
                for name, raw in timelines.encode(rebuilt.report(digest), host, identity["sources_sha256"],
                                                  identity["compiler"]).items():
                    (out/name).write_bytes(raw)
            else:
                write(out/"observations.json",rebuilt.report(digest))
        receipt = dict(format="rail.capture.1", marks=marks, ticks=len(rows), build=identity,
                       files={p.name: sha(p) for p in out.iterdir()})
        if report is not None:
            receipt.update(format="rail.capture.3" if "timeline.json" in receipt["files"] else "rail.capture.2",origin=host)
        if replay:
            require(json.dumps(receipt, sort_keys=True) == json.dumps(saved, sort_keys=True),
                    "replay differs from saved capture")
        write(out/"receipt.json", receipt)
        shutil.copytree(out, output)
        return dict(ticks=len(rows), observed=len(rebuilt), marks=marks, verified_replay=bool(replay),
                    timeline_sha256=receipt["files"].get("timeline.json"), trace=receipt["files"]["trace.json"])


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
    parser.add_argument("--observe",action="store_true",help="record approved live fields and app RGB digests")
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.project.resolve(), args.output.absolute(), args.host, args.replay, args.observe)))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, BrowserError) as error:
        parser.exit(1, str(error)+"\n")
