"""Black-box SDK install, independent app and controlled host exercise."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time


def require(ok, detail):
    if not ok:
        raise RuntimeError(detail)


def main(args):
    root = args.output.resolve()
    root.mkdir(parents=True)
    sdk = root / "bloodsport"
    env = os.environ.copy()
    begin = time.monotonic()
    report = dict(commands=[])

    def call(name, *argv, cwd=root, fail=None):
        start = time.monotonic()
        result = subprocess.run(argv, cwd=cwd, env=env, text=True, capture_output=True, timeout=360)
        row = dict(step=name, seconds=round(time.monotonic()-start, 3), exit=result.returncode)
        report["commands"].append(row)
        report["seconds"] = round(time.monotonic()-begin, 3)
        (root / "timings.json").write_text(json.dumps(report, indent=2) + "\n")
        require(result.returncode == int(bool(fail)) and (not fail or fail in result.stderr),
                f"{name} failed: {result.stderr[-1000:]} {result.stdout[-300:]}")
        return result.stdout.strip()

    call("checkout", "git", "clone", "--depth", "1", "--branch", args.ref,
         "https://github.com/kcc989/bloodsport.git", sdk)
    report["revision"] = call("revision", "git", "rev-parse", "HEAD", cwd=sdk)
    call("bootstrap", sdk / "scripts/bootstrap.sh", cwd=sdk)
    env["PATH"] = str(sdk / ".tools/blood") + os.pathsep + env["PATH"]
    cli = sdk / "tools/cli/bloodsport"
    pack = [sys.executable, sdk / "scripts/sdk.py"]
    guide = json.loads(call("discover", cli, "api", "--guide"))
    report["compiler"] = guide["compiler"]
    packages = {item["package"]: item for item in guide["packages"]}
    selected = ["bs_replay", "bs_inspector"]
    flags = sorted({flag for k in selected for flag in packages[k]["pack_flags"]})
    require("bs_custom_world" in [item["name"] for item in packages["bs_replay"]["examples"]],
            "expected a replay consumer")
    call("pack core", *pack, "core.tar.gz")
    create = [cli, "new", "rain", "--template", "observable", "--kit"]
    call("missing helpers", *create, "core.tar.gz", fail="--with-extras")
    require(not (root / "rain").exists(), "failed selection left a partial app")
    if args.web:
        flags.append("--with-hosts")
    call("pack selected", *pack, "kit.tar.gz", *flags)
    cfg = json.loads(call("install", *create, "kit.tar.gz"))
    app = root / "rain"
    require(cfg["kit"]["revision"] == report["revision"] and
            set(cfg["kit"]["requested"]) == set(selected), "unexpected kit")
    report["kit"] = cfg["kit"]
    symbols = json.loads(call("installed API", cli, "api", "--guide", "--workspace", app,
                              "--package", "bs_replay", "--symbol", "bs_replay.record_json"))
    replay = symbols["packages"][0]
    require(replay["symbols"][0]["file"].startswith("sdk/"), "wrong symbol origin")
    report["symbol"] = replay["symbols"][0]
    for command in replay["checks"]:
        call("installed " + " ".join(command[1:]), *command, cwd=app)

    # Author the consumer. Preserve generated dependencies and the staged file list.
    source = app / "app/main.blood"
    shutil.copyfile(sdk / "tools/cli/walkthrough/tank.blood.in", source)
    package = app / "app/package.blood"
    package.write_text(package.read_text().replace("bs_dispatch", "cistern"))
    for key in ("reload", "input_schema", "scenarios", "fuzz"):
        cfg.pop(key, None)
    cfg["isolated_sources"].remove("content.json")
    samples = dict(rain=dict(rain=10, draw=0), demand=dict(rain=6, draw=3), dry=dict(rain=0, draw=12))
    cfg.update(name="rain", entry="cistern.main", max_inputs=32, inputs=list(samples.values()),
               trace_schema=dict(id="water.1", streams={k: dict(kind="counter", type="integer", per_tick=True)
                                 for k in ["water.stored", "water.spilled"]}),
               audit=dict(protocol="bloodsport.audit.1", inputs=samples,
                          invariants=dict(capacity=dict(stream="water.stored", within=[0, 12]))))
    (app / "bloodsport.json").write_text(json.dumps(cfg, indent=2) + "\n")
    for action in ("check", "test"):
        call(action, cli, action, "--project", app, "--isolated")
    call("record", cli, "run", "--project", app, "--isolated", "--record", "rain.json")
    trace = json.loads((root / "rain.json").read_text())
    report["levels"] = [[s["value"] for s in tick["streams"]] for tick in trace["ticks"]]
    require(report["levels"] == [[10, 0], [9, 4], [0, 4]], "wrong volume or spill")
    call("resume", cli, "replay", "rain.json", "--project", app, "--isolated", "--from-tick", "1")
    call("invariants", cli, "audit", "--project", app, "--seed", "3", "--seed", "5", "--output", "suite")
    call("verify sources", *pack, "kit.tar.gz", "--audit", app / "sdk",
         "--package", "bs_replay", "--package", "bs_inspector")
    if args.web:
        call("graphics install", cli, "new", "meter", "--template", "graphics", "--kit", "kit.tar.gz")
        path = root / "meter/app/lib.blood"
        source = path.read_text()
        updated = source.replace("* 0.36", "* 0.15")
        require(updated != source, "expected editable radius")
        path.write_text(updated)
        for backend in ("native", "web"):
            data = json.loads(call(backend, cli, "audit", "--project", "meter", "--backend", backend,
                                   "--seed", "1", "--steps", "4", "--output", backend))
            report[backend] = data["candidate"]
        require((root / "native/1/candidate/trace.json").read_bytes() ==
                (root / "web/1/candidate/trace.json").read_bytes(), "different public telemetry")
        call("verify graphics", *pack, "kit.tar.gz", "--audit", "meter/sdk",
             "--package", "gfx", "--gfx-adapter", "triangle")
    print(json.dumps(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new working directory for checkout and external clients")
    parser.add_argument("--ref", default="main", help="trusted public repository branch or tag")
    parser.add_argument("--web", action="store_true", help="also build and audit native and Chromium graphics")
    main(parser.parse_args())
