"""Build an independent 50- or 200-body workload from the committed source kit."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

here = Path(__file__).resolve().parent
root = here.parents[2]
rig = root / "examples/rig-view"
sdk = root / "scripts/sdk.py"
wasm = "wasm32-unknown-unknown"


def run(*args, cwd=root):
    subprocess.run(args, cwd=cwd, timeout=420, check=True)


def build(out):
    out.mkdir()
    app, web, kit = out / "app", out / "web", out / "sdk"
    app.mkdir()
    web.mkdir()
    archive = out / "sdk.tar.gz"
    run(sys.executable, sdk, archive, "--with-hosts")
    names = ["physics", "animation", "assets", "gfx"]
    args = [arg for name in names for arg in ("--package", name)]
    args.extend(["--gfx-adapter", "lit"])
    run(sys.executable, sdk, archive, "--install", kit, *args)
    run(sys.executable, sdk, archive, "--audit", kit, *args)
    lock = json.loads((kit / "sdk.lock.json").read_text())
    if set(lock["packages"]) != {*names, "bloodshot"} or set(lock["hosts"]) != {"physics", "gfx", "assets"}:
        raise ValueError("unexpected client dependencies")
    members = ["app"] + ["sdk/" + p["path"] for p in lock["packages"].values()]
    (out / "workspace.blood").write_text(
        'Workspace { toolchain: "0.0.25", members: ' + json.dumps(members) + ' }\n')
    for name in ("main.blood", "main_exports.blood", "batch.blood", "batch_exports.blood"):
        shutil.copy(rig / name, app)
    for name in ("crowd.blood", "selection.blood", "package.blood"):
        shutil.copy(here / name, app)
    for name in ("lit.js", "lit.wgsl"):
        shutil.copy(kit / "backends/gfx-web" / name, web)
    for name in ("index.html", "bench.js", "solver.mjs", "profiles.json"):
        shutil.copy(here / name, web)
    run(sys.executable, rig / "knight.py")
    for name in ("knight.glb", "knight.rgba"):
        shutil.copy(root / "target/rig-view/web" / name, web)
    # Keep the installed tree immutable. Only the instrumented copy uses
    # the allocation counter. Its dependency graph still uses Cargo.lock.
    solver = out / "instrumented"
    shutil.copytree(kit / "backends/physics-rapier", solver)
    shutil.copy(here / "alloc.rs", solver / "src/crowd_alloc.rs")
    with (solver / "src/lib.rs").open("a") as f:
        f.write("\nmod crowd_alloc;\n")
    target = Path(os.environ.get("CARGO_TARGET_DIR", out / "cargo")).resolve()
    run("cargo", "build", "--target", wasm, "--release", "--locked", "--target-dir", target, cwd=solver)
    shutil.copy(target / wasm / "release/bloodsport_rapier.wasm", web / "solver.wasm")
    run("blood", "check", cwd=out)
    run("blood", "build", "rig_view", "--release", "--target", wasm, "--emit", "cdylib",
        "-o", web / "app.wasm", cwd=out)
    report = dict(revision=lock["revision"], archive=lock["archive_sha256"],
                  sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(web.iterdir())})
    (out / "build.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    build(parser.parse_args().out.resolve())
