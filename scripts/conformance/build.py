"""Build a trusted external trace application using only a local kit and app files."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from rebuild import compile_targets, run

here = Path(__file__).resolve().parent
root = here.parents[1]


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
    # Blood follows transitive tests in the root workspace. Keep native
    # solver tests local to the installed app where the archive is linked.
    if (app / "host_tests.blood.in").is_file():
        shutil.copyfile(app / "host_tests.blood.in", src / "host_tests.blood")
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
    if (app / "package.web").is_file():
        shutil.copyfile(app / "package.web", src / "package.web")
    if not steering:
        for script in ("check.py", "rebuild.py"):
            shutil.copy(here / script, project)
        shutil.copy(here / ("indexed.c" if indexed else "capture.c"), project / "capture.c")
    compile_targets(project, config, verify_graph)
    if steering:
        shutil.copy(app / "index.html", web)
        return
    shader = sdk / "vendor/bloodshot/src/linux"
    js = sdk / "backends/gfx-web"
    resources = ([here / "indexed.js", js / "list.js", js / "list.wgsl"] if indexed else
                 [js / "triangle.js", shader / "geometry.wgsl.inc"])
    for path in (here / "index.html", *resources, sdk / "vendor/bloodshot/LICENSE",
                 sdk / "vendor/bloodshot/THIRD-PARTY-NOTICES.md"):
        shutil.copy(path, web)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("application", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    build(args.application.resolve(), args.destination.resolve(), args.archive)
