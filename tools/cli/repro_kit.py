"""A public starter + typed numeric evidence. Never archive the caller's workspace."""
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import adapters
import explorer
import parity
import reproduce

ROOT = Path(__file__).resolve().parents[2]
REVISION = "16c04f98d551095fa9af5cfc69864a1cd1570388"
FORMAT = "bloodsport.repro-kit.1"
MODULES = ("adapters", "explorer", "hosts", "parity", "portable", "projects",
           "replay_host", "reproduce", "scenarios", "sessions")
RUNNER = '''"""Run this trusted source kit with python3 -I run.py OUTPUT.json."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

if not sys.flags.isolated or len(sys.argv) != 2:
    sys.exit("usage: python3 -I run.py OUTPUT.json")
root = Path(__file__).resolve().parent
output = Path(sys.argv[1]).absolute()
with tempfile.TemporaryDirectory() as work:
    stage = Path(work)
    manifest = json.loads((root / "kit.json").read_bytes())
    for name, expected in manifest["files"].items():
        if Path(name).is_absolute() or ".." in Path(name).parts:
            sys.exit("invalid source path")
        source = root / name
        if not source.resolve().is_relative_to(root) or source.resolve() != source:
            sys.exit("unexpected source path")
        data = source.read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            sys.exit("digest mismatch: " + name)
        target = stage / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    os.chdir(stage)
    os.environ["CARGO_TARGET_DIR"] = str(stage / "target")
    sys.path.insert(0, str(stage / "cli"))
    import reproduce
    args = SimpleNamespace(adapter=None, atol=0, bundle=stage / "case", output=output, pixels=None)
    app = stage / "project"
    config = json.loads((app / "bloodsport.json").read_bytes())
    sys.exit(reproduce.run(args, app, config, stage))
'''
GUIDE = """Bloodsport reduced native repro, local evaluation only

Review this source kit before executing it. The manifest detects changes,
but does not authenticate a third-party archive. Run in an extracted folder
on Linux x86-64 with Python 3.10+, Blood 0.0.25 and Clang.

python3 -I run.py result.json

Exit zero means the same assertion failed at the same index and every
recorded observation matched. Use a new result filename. A fresh temporary
directory holds builds and only manifest-listed files are staged. This is
build isolation, not an OS security boundary. Physics needs Cargo and the
locked crates in the cache or registry access. Set CARGO_NET_OFFLINE=true
to require a populated local cache. No browser or GPU is needed.

Sources come from the pinned public starter. The archive contains the
reduced numeric case and browser observations. It excludes original app
sources, device details, file paths, images, logs and raw snapshots.
The app's private code and visuals cannot be reconstructed with this kit.
No general redistribution license has been selected for Bloodsport.
See NOTICE/ and the locked dependency declarations for upstream terms.
"""


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=ROOT)


def reference(tmp, template):
    # Read only named, committed public objects. Never consult working tree contents.
    sdk = tmp / "sdk"
    if subprocess.run(["git", "--no-replace-objects", "cat-file", "-e", REVISION],
                      cwd=ROOT, stderr=subprocess.DEVNULL).returncode:
        raise ValueError(f"checkout needs the pinned public Git object {REVISION}")
    paths = [f"tools/cli/{m}.py" for m in MODULES]
    paths += ["tools/cli/host.js", "tools/cli/scene_hooks.txt", "backends/gfx-web/triangle.js",
              "vendor/bloodshot/LICENSE", "vendor/bloodshot/THIRD-PARTY-NOTICES.md",
              "vendor/bloodshot/src/linux/geometry.wgsl.inc", "docs/DEPENDENCIES.md"]
    roots = ["packages/gfx"]
    if template == "physics":
        roots += ["packages/input", "packages/physics", "backends/physics-rapier/src"]
        paths += ["examples/interactive-platform/" + f for f in ("package.web", "scene.blood", "index.html")]
        paths += ["backends/physics-rapier/" + f for f in ("Cargo.toml", "Cargo.lock", "reuse.json")]
        paths.append("backends/platform-web/host.js")
    else:
        paths += ["examples/draw/" + f for f in ("lib.blood", "exports.blood", "package.blood", "index.html")]
    paths += [p for p in git("ls-tree", "-r", "--name-only", REVISION, "--", *roots).decode().splitlines()
              if p.endswith((".blood", ".rs"))]
    for name in paths:
        dest = sdk / name
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_bytes(git("show", REVISION + ":" + name))
    app = tmp / "project"
    cli = sdk / "tools/cli"
    subprocess.run([sys.executable, "-I", "-B", "-c",
                    "import sys,pathlib; sys.path.insert(0,sys.argv[1]); import projects; "
                    "projects.create(pathlib.Path(sys.argv[2]),sys.argv[3])", cli, app, template],
                   cwd=tmp, stdout=subprocess.DEVNULL, check=True)
    files = {"run.py": RUNNER.encode(), "README.txt": GUIDE.encode()}
    for name in MODULES:
        files[f"cli/{name}.py"] = (cli / (name + ".py")).read_bytes()
    for path in app.rglob("*"):
        if path.is_file() and path.relative_to(app).parts[0] in ("app", "solver", "packages", "workspace.blood"):
            files[path.relative_to(tmp).as_posix()] = path.read_bytes()
    for name in ("vendor/bloodshot/LICENSE", "vendor/bloodshot/THIRD-PARTY-NOTICES.md", "docs/DEPENDENCIES.md"):
        files["NOTICE/" + Path(name).name] = (sdk / name).read_bytes()
    return files, json.loads((app / "bloodsport.json").read_bytes())


def numeric(value):
    if type(value) not in (float, int) or not abs(value) <= 1e9 or not math.isfinite(value):
        raise ValueError("expected bounded public numeric data")
    return value


def read(folder, name):
    path = folder / name
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024*1024:
        raise ValueError("expected regular case files up to 1 MiB")
    return json.loads(path.read_bytes())


def sanitize(folder, config):
    report = read(folder, "report.json")
    inputs = read(folder, "reduced.json")
    proof = read(folder, "reduced-trace.json")
    if report["reduced_sha256"] != parity.sha(inputs) or report["proof_sha256"] != parity.sha(proof):
        raise ValueError("case digest mismatch")
    contract = config["explorer"]
    given = report["contract"]
    if any(contract[k] != given[k] for k in ("protocol", "native", "frame", "tick")):
        raise ValueError("incompatible public starter")
    if set(given["ranges"]) != set(contract["ranges"]):
        raise ValueError("expected only starter range fields")
    for name in contract["ranges"]:
        low, high = given["ranges"][name]
        if numeric(low) > numeric(high):
            raise ValueError("invalid range")
        contract["ranges"][name] = [low, high]
    explorer.validate_commands(inputs)
    for cmd in inputs:
        if "input" in cmd:
            raise ValueError("opaque app inputs are private")
        if "content" in cmd:
            data = cmd["content"]
            rule = config["reload"]
            if (set(data) != {"schema", "snapshot", "fields"} or set(data["fields"]) != {"scale"}
                    or any(data[k] != rule[k] for k in ("schema", "snapshot"))
                    or not .25 <= numeric(data["fields"]["scale"]) <= 1.25):
                raise ValueError("unexpected content")
    names = ("frame", "tick", "width", "height", "x", "y", "radius", "error", "generation", "scale")
    rows = [{key:numeric(row[key]) for key in names} for row in proof["rows"]]
    reason = reproduce.failure(contract, inputs, rows)
    if not reason or reason["index"] != len(inputs)-1:
        raise ValueError("expected a starter assertion at the last command")
    index = reason.pop("index")
    if proof["failure"] != reason or proof["index"] != index:
        raise ValueError("inconsistent assertion")
    safe = dict(index=index, failure=reason, rows=rows, renderer="redacted")
    metadata = dict(browser="redacted", files={}, project=config["name"], contract=contract,
                    reduced_sha256=parity.sha(inputs), proof_sha256=parity.sha(safe))
    return {"project/bloodsport.json":config, "case/report.json":metadata,
            "case/reduced.json":inputs, "case/reduced-trace.json":safe}


def export(args):
    if args.output.exists():
        raise ValueError("expected a new output file")
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        files, config = reference(tmp, args.template)
        for key, data in sanitize(args.bundle, config).items():
            files[key] = (adapters.canonical(data)+"\n").encode()
        meta = dict(format=FORMAT, revision=REVISION, template=args.template,
                    files={key:hashlib.sha256(data).hexdigest() for key, data in files.items()})
        files["kit.json"] = (adapters.canonical(meta)+"\n").encode()
        stage = tmp / "verify"
        for key, data in files.items():
            dest = stage / key
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        # Refuse to export a case requiring unpublished app behavior.
        run = subprocess.run([sys.executable, "-I", stage / "run.py", tmp / "validation.json"],
                             cwd=tmp, stdout=subprocess.PIPE)
        if run.returncode:
            raise ValueError("isolated starter replay failed, no archive written")
        with ZipFile(args.output, "x") as archive:
            for name in sorted(files):
                archive.writestr(ZipInfo(name), files[name], compress_type=ZIP_DEFLATED)
    print(adapters.canonical(dict(format=FORMAT, revision=REVISION, template=args.template,
                                  sha256=hashlib.sha256(args.output.read_bytes()).hexdigest(),
                                  files=len(files), verified=True)))
