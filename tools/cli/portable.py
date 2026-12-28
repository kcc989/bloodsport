"""Build application-owned web hosts and Linux libraries from local sources."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

import hosts
import diagnostics
from portable_build import RUST, SOLVER, WASM, build, verify

ROOT = Path(__file__).resolve().parents[2]
HOSTS = ("graphics", "physics")
PROTOCOL = "webgpu.v1"


def create(folder, template, sources=ROOT):
    physics = template == "physics"
    source = ROOT / "examples" / ("interactive-platform" if physics else "draw")
    app = folder / "app"
    web = folder / "web"
    web.mkdir()
    if physics:
        shutil.copy(source / "package.web", app / "package.blood")
        manifest = (source / "package.web").read_text()
        (app / "package.native").write_text("".join(
            line for line in manifest.splitlines(True) if "common: Link" not in line))
        shutil.copy(source / "scene.blood", app)
        shutil.copy(sources / "backends/platform-web/host.js", web)
        solver = sources / SOLVER
        shutil.copy(solver / "reuse.json", web / "solver-reuse.json")
        if sources != ROOT:
            shutil.copyfile(Path(__file__).with_name("portable_build.py"), folder / "build.py")
            (folder / "rust-toolchain.toml").write_text(
                f'[toolchain]\nchannel = "{RUST}"\nprofile = "minimal"\n')
        else:
            # Fresh mtimes prevent a shared Cargo target from reusing an older local bridge.
            shutil.copytree(solver / "src", folder / "solver/src", copy_function=shutil.copyfile)
            for file in ("Cargo.toml", "Cargo.lock", "reuse.json"):
                shutil.copy(solver / file, folder / "solver")
    else:
        for file in ("lib.blood", "exports.blood"):
            shutil.copy(source / file, app)
        prefix = "../packages/" if sources == ROOT else "../sdk/packages/"
        manifest = (source / "package.blood").read_text().replace("../../packages/", prefix)
        (app / "package.blood").write_text(manifest)
    hooks = hosts.install(source, web, physics)
    shutil.copy(sources / "backends/gfx-web/triangle.js", web)
    for file in ("LICENSE", "THIRD-PARTY-NOTICES.md", "src/linux/geometry.wgsl.inc"):
        shutil.copy(sources / "vendor/bloodshot" / file, web)
    pins = dict(line.split("=", 1) for line in (sources / "vendor/bloodshot.lock").read_text().splitlines())
    (web / "SOURCE.txt").write_text(
        f"geometry.wgsl.inc from Bloodshot src/linux at {pins['revision']}\n")
    return (["packages/gfx"] + (["packages/input", "packages/physics"] if physics else []),
            dict(name=template, entry="launch" if physics else "draw", protocol=PROTOCOL,
                 module="scene" if physics else "draw", solver=physics, **hooks))


def doctor(config, folder=None):
    checks = {}
    def probe(key, command, expected=""):
        try:
            result = subprocess.check_output(command, text=True, stderr=subprocess.STDOUT, timeout=10, cwd=folder)
            checks[key] = dict(ok=expected in result, detail=result.strip()[:300])
        except (OSError, subprocess.SubprocessError) as error:
            checks[key] = dict(ok=False, detail=str(error))

    probe("blood", ["blood", "--version"], "blood 0.0.25 ")
    probe("cc", [os.getenv("BLOOD_CC", "clang"), "--version"])
    web = config["protocol"] == PROTOCOL
    if web:
        probe("wasm-ld", ["wasm-ld", "--version"])
        if config["solver"]:
            if "kit" in config:
                try:
                    verify(folder, config)
                    checks["sdk"] = dict(ok=True, detail=config["kit"]["revision"])
                except (OSError, ValueError, KeyError) as error:
                    checks["sdk"] = dict(ok=False, detail=str(error))
            pin = RUST + " " if "kit" in config else ""
            probe("cargo", ["cargo", "--version"], pin)
            probe("rustc", ["rustc", "--version"], pin)
            probe("target", ["rustc", "--print", "target-libdir", "--target", WASM])
            if checks["target"]["ok"]:
                checks["target"]["ok"] = any(Path(checks["target"]["detail"]).glob("libcore-*.rlib"))
    ok = all(check["ok"] for check in checks.values())
    print(json.dumps(dict(ok=ok, tools=checks, platform=platform.system(),
                          runtime="WebGPU browser required, untested" if web else "native")))
    if not ok:
        diagnostics.note("probe_failed", "Repair failed dependencies and repeat doctor.",
                         tools={k: v["detail"] for k, v in checks.items() if not v["ok"]})
        raise SystemExit(1)


def server(folder, port, content=None):
    class Handler(SimpleHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/content.json" and content:
                try:
                    if content.is_symlink() or not content.is_file():
                        raise ValueError()
                    with content.open("rb") as file:
                        data = file.read(65537)
                    if len(data) > 65536:
                        raise ValueError()
                except (ValueError, OSError):
                    self.send_error(400)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
            else:
                super().do_GET()


    if not 0 <= port <= 65535:
        raise ValueError("invalid port")
    return ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=str(folder)))


def serve(folder, port, content):
    with server(folder, port, content) as host:
        print(f"http://127.0.0.1:{host.server_port}/", flush=True)
        try:
            host.serve_forever()
        except KeyboardInterrupt:
            pass
