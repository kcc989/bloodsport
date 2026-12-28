"""Build a trusted external trace application using only a local kit and app files."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

here = Path(__file__).resolve().parent
root = here.parents[1]


def run(*args, **options):
    subprocess.run(args, check=True, **options)


def verify_graph(project, config):
    info = json.loads(subprocess.check_output(
        [root / "tools/cli/bloodsport", "api", "--workspace", project], cwd=project))
    packages = {p["name"]: p for p in info["packages"]}
    lock = json.loads((project / "sdk/sdk.lock.json").read_text())
    if set(packages) != set(lock["packages"]) | {config["name"]}:
        raise ValueError("unexpected workspace members")
    for name, item in lock["packages"].items():
        p = packages[name]
        if (p["source"]["path"] != "sdk/" + item["path"]
                or any(p[key] != item[key] for key in ("version", "deps", "caps", "allow_ffi"))):
            raise ValueError(f"installed package differs from lock: {name}")
    if not set(config["packages"]) <= set(packages[config["name"]]["deps"]):
        raise ValueError("app must declare selected packages")


def build(app, project, archive):
    config = json.loads((app / "conformance.json").read_text())
    profile = config.get("profile", "triangle")
    if profile not in ("triangle", "indexed", "steering"):
        raise ValueError("unknown trace profile")
    indexed = profile == "indexed"
    name = config["name"]
    if not re.fullmatch("[A-Za-z_][A-Za-z0-9_]*", name):
        raise ValueError("invalid package name")
    steering = profile == "steering"
    if steering and set(config["packages"]) != {"physics", "bloodsport.nav"}:
        raise ValueError("steering requires physics and bloodsport.nav only")
    if not steering and "bloodsport.nav" in config["packages"]:
        raise ValueError("select the steering profile to build the Detour WASM host")
    if not steering and "gfx" not in config["packages"]:
        raise ValueError("the trace requires gfx")
    project.mkdir()
    src = project / "app"
    src.mkdir()
    for source in app.glob("*.blood"):
        shutil.copyfile(source, src / source.name)
    web = project / "web"
    web.mkdir()
    shutil.copyfile(app / "conformance.json", web / "conformance.json")
    sdk = project / "sdk"
    installer = [sys.executable, root / "scripts/sdk.py"]
    if not archive:
        archive = project / "kit.tar.gz"
        run(*installer, archive, "--with-hosts")
    choices = [arg for pkg in config["packages"] for arg in ("--package", pkg)]
    if not steering:
        choices.extend(["--gfx-adapter", profile])
    members = json.loads(subprocess.check_output([*installer, archive, "--install", sdk, *choices]))
    lock = json.loads((sdk / "sdk.lock.json").read_text())
    required_hosts = {"physics", "bloodsport.nav", "gfx"}.intersection(config["packages"])
    if not required_hosts <= lock.get("hosts", {}).keys():
        raise ValueError("build the source kit with --with-hosts")
    run(*installer, archive, "--audit", sdk, *choices, stdout=subprocess.DEVNULL)
    if indexed and not (sdk / "backends/gfx-web/list.js").exists():
        raise ValueError("this archive predates indexed rendering, repack with --with-hosts")
    (project / "workspace.blood").write_text(
        'Workspace { toolchain: "0.0.25", members: ' + json.dumps(["app", *members]) + ' }\n')
    verify_graph(project, config)
    run("blood", "check", cwd=project)
    wasm = "wasm32-unknown-unknown"
    if steering:
        if not os.getenv("WASI_SDK_PATH"):
            raise ValueError("set WASI_SDK_PATH to the absolute WASI SDK 25 prefix")
        run("sh", "packages/nav/build.sh", cwd=sdk)
        run("sh", "backends/nav-web/build-steering.sh", cwd=sdk)
        shutil.copy(sdk / "target/avoid.wasm", web)
        shutil.copy(sdk / "backends/nav-web/steering.mjs", web)
    if "physics" in config["packages"]:
        solver = sdk / "backends/physics-rapier"
        target = Path(os.environ.get("CARGO_TARGET_DIR", project / "cargo")).resolve()
        cargo = ["cargo", "build", "--locked", "--release", "--target-dir", target]
        run(*cargo, cwd=solver)
        native = sdk / "packages/physics/native"
        native.mkdir()
        shutil.copy(target / "release/libbloodsport_rapier.a", native)
        run(*cargo, "--target", wasm, cwd=solver)
        shutil.copyfile(target / wasm / "release/bloodsport_rapier.wasm", web / "solver.wasm")
    run("blood", "build", name, "--emit", "cdylib", "--emit-header", "trace.h",
        "-o", "libtrace.so", cwd=project)
    manifest = src / "package.blood"
    manifests = [manifest]
    if steering:
        manifests.append(sdk / "packages/nav/package.blood")
    original = {path: path.read_bytes() for path in manifests}
    try:
        if (app / "package.web").exists():
            shutil.copyfile(app / "package.web", manifest)
        if steering:
            shutil.copyfile(sdk / "packages/nav/package.web", manifests[1])
        verify_graph(project, config)
        run("blood", "build", name, "--target", wasm, "--emit", "cdylib",
            "-o", "web/app.wasm", cwd=project)
    finally:
        for path, data in original.items():
            path.write_bytes(data)
    if steering:
        shutil.copy(app / "index.html", web)
        return
    wgpu = Path(os.environ["WGPU_HOME"]).resolve()
    shader = sdk / "vendor/bloodshot/src/linux"
    js = sdk / "backends/gfx-web"
    resources = ([here / "indexed.js", js / "list.js", js / "list.wgsl"] if indexed else
                 [js / "triangle.js", shader / "geometry.wgsl.inc"])
    for path in (here / "index.html", *resources, sdk / "vendor/bloodshot/LICENSE",
                 sdk / "vendor/bloodshot/THIRD-PARTY-NOTICES.md"):
        shutil.copy(path, web)
    shutil.copy(here / ("indexed.c" if indexed else "capture.c"), project / "capture.c")
    run("clang", "-std=c23", "-I" + str(wgpu / "include"), "-Isdk/backends/gfx-wgpu",
        "-I" + str(shader), "--embed-dir=" + str(shader), "--embed-dir=" + str(js),
        "-DFRAME=" + name + "_Frame", "capture.c", "-L" + str(wgpu / "lib"),
        "-lwgpu_native", "-o", "capture", cwd=project)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("application", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    build(args.application.resolve(), args.destination.resolve(), args.archive)
