"""Recompile a trusted local trace project against its installed packages."""
import json
import os
from pathlib import Path
import shutil
import subprocess


def run(*args, **options):
    subprocess.run(args, check=True, **options)


def compile_targets(project, config, graph_check=None):
    name = config["name"]
    steering = config.get("profile") == "steering"
    src, sdk, web = project / "app", project / "sdk", project / "web"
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
        native.mkdir(exist_ok=True)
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
        if (src / "package.web").exists():
            shutil.copyfile(src / "package.web", manifest)
        if steering:
            shutil.copyfile(sdk / "packages/nav/package.web", manifests[1])
        if graph_check:
            graph_check(project, config)
        run("blood", "build", name, "--target", wasm, "--emit", "cdylib",
            "-o", "web/app.wasm", cwd=project)
    finally:
        for path, data in original.items():
            path.write_bytes(data)
    if steering:
        return
    wgpu = Path(os.environ["WGPU_HOME"]).resolve()
    shader = sdk / "vendor/bloodshot/src/linux"
    js = sdk / "backends/gfx-web"
    run("clang", "-std=c23", "-I" + str(wgpu / "include"), "-Isdk/backends/gfx-wgpu",
        "-I" + str(shader), "--embed-dir=" + str(shader), "--embed-dir=" + str(js),
        "-DFRAME=" + name + "_Frame", "capture.c", "-L" + str(wgpu / "lib"),
        "-lwgpu_native", "-o", "capture", cwd=project)


if __name__ == "__main__":
    project = Path(__file__).resolve().parent
    run("sha256sum", "--quiet", "-c", "SHA256SUMS", cwd=project / "sdk")
    compile_targets(project, json.loads((project / "web/conformance.json").read_text()))
