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
    if (project / "app/package.web").is_file():
        # Never expose web linker flags to a native build, even on interruption.
        with tempfile.TemporaryDirectory() as directory:
            stage = Path(directory)
            shutil.copy(project / "workspace.blood", stage)
            shutil.copytree(project / "app", stage / "app")
            shutil.copytree(sdk, stage / "sdk", ignore=shutil.ignore_patterns("target", "native"))
            shutil.copyfile(stage / "app/package.web", stage / "app/package.blood")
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
    build_native(project, "packet.main")


def build_native(project, entry, app=False):
    """Build the program in project/native against the installed packages.

    With `app`, the program also gets the sources of the application, but not
    its *_exports.blood files, because a program cannot call an export.
    WGPU_HOME is the prefix from scripts/bgpu.sh.
    """
    sdk = project / "sdk"
    lock = json.loads((sdk / "sdk.lock.json").read_text())
    with tempfile.TemporaryDirectory() as directory:
        stage = Path(directory) / "program"
        stage.mkdir()
        if app:
            for source in (project / "app").glob("*.blood"):
                if source.name != "package.blood" and not source.name.endswith("_exports.blood"):
                    shutil.copy(source, stage)
        shutil.copytree(project / "native", stage, dirs_exist_ok=True)
        packages = {name: sdk / item["path"] for name, item in lock["packages"].items()}
        if "physics" in packages:
            # The installed package stays unchanged for the audit.
            staged = shutil.copytree(packages["physics"], Path(directory) / "physics")
            solver = Path(os.environ.get("CARGO_TARGET_DIR", project / "cargo")).resolve()
            (staged / "native").mkdir(exist_ok=True)
            shutil.copy(solver / "release/libbloodsport_rapier.a", staged / "native")
            packages["physics"] = staged
        output = Path(directory) / "capture"
        run("bash", sdk / "backends/gfx-native/build.sh", output, entry, *packages.values(), stage)
        shutil.copy(output, project)


if __name__ == "__main__":
    project = Path(__file__).resolve().parent
    run("sha256sum", "--quiet", "-c", "SHA256SUMS", cwd=project / "sdk")
    compile_targets(project, json.loads((project / "web/conformance.json").read_text()))
