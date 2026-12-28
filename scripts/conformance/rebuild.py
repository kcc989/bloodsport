"""Recompile a trusted local trace project against its installed packages."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def run(*args, **options):
    subprocess.run(args, check=True, **options)


def compile_targets(project, config, graph_check=None):
    name = config["name"]
    steering = config.get("profile") == "steering"
    stage_solver = config.get("profile") in ("locomotion", "radial")
    sdk, web = project / "sdk", project / "web"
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
        if not stage_solver:
            native = sdk / "packages/physics/native"
            native.mkdir(exist_ok=True)
            shutil.copy(target / "release/libbloodsport_rapier.a", native)
        run(*cargo, "--target", wasm, cwd=solver)
        shutil.copyfile(target / wasm / "release/bloodsport_rapier.wasm", web / "solver.wasm")
    native_build = ["blood", "build", name, "--emit", "cdylib", "--emit-header", "trace.h",
                    "-o", "libtrace.so"]
    if stage_solver:
        # Leave every installed SDK entry unchanged for the post-build audit.
        with tempfile.TemporaryDirectory() as directory:
            stage = Path(directory)
            shutil.copy(project / "workspace.blood", stage)
            shutil.copytree(project / "app", stage / "app")
            shutil.copytree(sdk, stage / "sdk")
            native = stage / "sdk/packages/physics/native"
            native.mkdir(exist_ok=True)
            shutil.copy(target / "release/libbloodsport_rapier.a", native)
            run(*native_build, cwd=stage)
            for output in ("trace.h", "libtrace.so"):
                shutil.copy(stage / output, project)
    else:
        run(*native_build, cwd=project)
    if steering or (project / "app/package.web").is_file():
        # Never expose web linker flags to a native build, even on interruption.
        with tempfile.TemporaryDirectory() as directory:
            stage = Path(directory)
            shutil.copy(project / "workspace.blood", stage)
            shutil.copytree(project / "app", stage / "app")
            shutil.copytree(sdk, stage / "sdk", ignore=shutil.ignore_patterns("target", "native"))
            for member in ("app", "sdk/packages/nav") if steering else ("app",):
                if (stage / member / "package.web").is_file():
                    shutil.copyfile(stage / member / "package.web", stage / member / "package.blood")
            if graph_check:
                graph_check(stage, config)
            run("blood", "build", name, "--target", wasm, "--emit", "cdylib",
                "-o", "app.wasm", cwd=stage)
            shutil.copyfile(stage / "app.wasm", web / "app.wasm")
    else:
        run("blood", "build", name, "--target", wasm, "--emit", "cdylib",
            "-o", "web/app.wasm", cwd=project)
    if steering or stage_solver:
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
