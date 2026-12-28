"""Local Blood program registration, standalone templates and process measurements."""
from io import BytesIO
import hashlib
import json
import platform
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

import adapters

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ("minimal", "observable")
CONFIG = "bloodsport.json"
MINIMAL = """namespace starter

pub fn ticks(elapsed: u32) -> u64 {
    if bs_clock.advance(16, 0, elapsed, 4) is .Some(batch) { return batch.ticks }
    0
}

pub fn main() needs { std.sys.Stdio } fails { std.sys.IoError } {
    std.sys.Stdio.write_out("ticks=${ticks(32)}\\n")?
}

test "application chooses its catch-up limit" {
    assert ticks(32) == 2
    assert ticks(1000) == 4
}
"""


def create(folder, template):
    folder.mkdir(parents=True)
    app = folder / "app"
    app.mkdir()
    if template == "minimal":
        dependencies = ["extras/clock"]
        (app / "main.blood").write_text(MINIMAL)
        (app / "package.blood").write_text(
            'Package { name: "starter", entry: "starter.main", caps: [.Stdio], '
            'deps: [Dep { name: "bs_clock" }] }\n')
        config = dict(name="starter", entry="starter.main", protocol="native")
    else:
        dependencies = ["extras/replay", "tools/inspector"]
        for path in (ROOT / "tools/cli/dispatch").glob("*.blood"):
            shutil.copyfile(path, app / path.name)
        config = dict(name="my-queue", entry="bs_dispatch.main", protocol=adapters.FORMAT,
                      inputs=adapters.DEMO)
    for dep in dependencies:
        dest = folder / dep
        dest.mkdir(parents=True)
        for path in (ROOT / dep).iterdir():
            if path.suffix == ".blood" or path.name.startswith("LICENSE"):
                shutil.copyfile(path, dest / path.name)
    members = json.dumps(["app", *dependencies])
    (folder / "workspace.blood").write_text(
        'Workspace { toolchain: "0.0.25", members: ' + members + ' }\n')
    (folder / CONFIG).write_text(json.dumps(config, indent=2) + "\n")
    (folder / ".gitignore").write_text(".blood/\n")
    print(json.dumps(config))


def registration(folder):
    data = json.loads((folder / CONFIG).read_text())
    if (not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]*", data["name"])
            or not re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+", data["entry"])
            or data["protocol"] not in ("native", adapters.FORMAT)):
        raise ValueError("invalid local program registration")
    return data


def benchmark(binary, name, commands, repeats, cwd):
    """Measure complete processes after warmup, outside compilation and validation."""
    if not 1 <= repeats <= 100:
        raise ValueError("expected 1..100 repetitions")
    payload = b""
    if commands is not None:
        if type(commands) is not list or not 1 <= len(commands) <= 100000:
            raise ValueError("expected an array of 1..100000 commands")
        request = dict(start=0, previous=dict(lo=0, hi=0), snapshot=None,
                       commands=[adapters.canonical(c) for c in commands])
        payload = adapters.canonical(request).encode()
        if len(payload) > 16 * 1024 * 1024:
            raise ValueError("adapter request exceeds 16 MiB")
    times = []
    baseline = None
    for i in range(repeats + 1):
        start = time.perf_counter_ns()
        data = subprocess.check_output([binary], input=payload, cwd=cwd)
        elapsed = time.perf_counter_ns() - start
        if not i:
            if commands is not None:
                adapters.read_trace(BytesIO(data), name, commands, 0, None, None, None)
            baseline = hashlib.sha256(data).hexdigest()
        else:
            if hashlib.sha256(data).hexdigest() != baseline:
                raise ValueError(f"output changed on measured run {i}")
            times.append(elapsed)
    print(json.dumps(dict(name=name, system=platform.platform(), machine=platform.machine(),
                          blood=subprocess.check_output(["blood", "--version"], text=True, cwd=cwd).strip(),
                          scope="native process including startup and stdio",
                          binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                          input_sha256=hashlib.sha256(payload).hexdigest(),
                          stdout_sha256=baseline, samples_ns=times,
                          median_ns=statistics.median(times))))


def prepare(args, tmp):
    folder = args.project.resolve(strict=True)
    config = registration(folder)
    name = config["name"]
    if args.command == "describe":
        print(json.dumps(config))
        return
    if args.command in ("check", "test"):
        subprocess.run(["blood", args.command], cwd=folder, check=True)
        return
    if getattr(args, "adapter", None) or getattr(args, "example", None):
        raise ValueError("project supplies its own entry point")
    binary = (tmp / "program").resolve()
    subprocess.run(["blood", "build", config["entry"], "-o", binary], check=True,
                   cwd=folder, stdout=sys.stderr)
    if config["protocol"] == "native":
        if args.command == "bench":
            if args.inputs:
                raise ValueError("native benchmark takes no input file")
            return benchmark(binary, name, None, args.repeat, folder)
        if args.command != "run" or args.record or args.live or args.inputs:
            raise ValueError("this program exposes no replay or inspection hooks")
        subprocess.run([binary], cwd=folder, check=True)
        return
    if args.command == "bench":
        inputs = json.loads(args.inputs.read_text()) if args.inputs else config["inputs"]
        if inputs is None:
            raise ValueError("expected an array of commands")
        return benchmark(binary, name, inputs, args.repeat, folder)
    return config, binary
