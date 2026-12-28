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

ROOT = Path(__file__).resolve().parents[2]
WASM = "wasm32-unknown-unknown"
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
        shutil.copy(ROOT / "backends/platform-web/host.js", web)
        solver = ROOT / "backends/physics-rapier"
        shutil.copy(solver / "reuse.json", web / "solver-reuse.json")
        # Fresh mtimes prevent a shared Cargo target from reusing an older local bridge.
        shutil.copytree(solver / "src", folder / "solver/src", copy_function=shutil.copyfile)
        for file in ("Cargo.toml", "Cargo.lock", "reuse.json"):
            shutil.copy(solver / file, folder / "solver")
    else:
        shutil.copy(source / "lib.blood", app)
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


def doctor(config):
    checks = {}
    def probe(key, command, expected=""):
        try:
            result = subprocess.check_output(command, text=True, stderr=subprocess.STDOUT, timeout=10)
            checks[key] = dict(ok=expected in result, detail=result.strip()[:300])
        except (OSError, subprocess.SubprocessError) as error:
            checks[key] = dict(ok=False, detail=str(error))

    probe("blood", ["blood", "--version"], "blood 0.0.25 ")
    probe("cc", [os.getenv("BLOOD_CC", "clang"), "--version"])
    web = config["protocol"] == PROTOCOL
    if web:
        probe("wasm-ld", ["wasm-ld", "--version"])
        if config["solver"]:
            probe("cargo", ["cargo", "--version"])
            probe("rustc", ["rustc", "--version"])
            probe("target", ["rustc", "--print", "target-libdir", "--target", WASM])
            if checks["target"]["ok"]:
                checks["target"]["ok"] = any(Path(checks["target"]["detail"]).glob("libcore-*.rlib"))
    ok = all(check["ok"] for check in checks.values())
    print(json.dumps(dict(ok=ok, tools=checks, platform=platform.system(),
                          runtime="WebGPU browser required, untested" if web else "native")))
    if not ok:
        raise SystemExit(1)


def build(folder, config, out, native=False, tests=False):
    if native and platform.system() != "Linux":
        raise ValueError("native host libraries currently target Linux")
    entry, module = config["entry"], config["module"]
    out.mkdir(parents=True)
    if not native:
        public = folder / "web"
        if public.is_symlink() or any(path.is_symlink() for path in public.rglob("*")):
            raise ValueError("web directory cannot contain symlinks")
        shutil.copytree(public, out, dirs_exist_ok=True)
    work = folder
    if native and config["solver"]:
        # Remove WASM-only linker flags in a disposable workspace.
        work = out / "stage"
        for path in ("app", "packages"):
            shutil.copytree(folder / path, work / path, ignore=shutil.ignore_patterns("native"))
        shutil.copy(folder / "workspace.blood", work)
        shutil.copy(work / "app/package.native", work / "app/package.blood")
    if config["solver"]:
        target = Path(os.environ.get("CARGO_TARGET_DIR", folder / "solver/target")).resolve()
        subprocess.run(["cargo", "build", "--locked", "--release", "--target-dir", target,
                        *([] if native else ["--target", WASM])], cwd=folder / "solver", check=True,
                       stdout=sys.stderr)
        if native:
            dest = work / "packages/physics/native"
            dest.mkdir()
            shutil.copy(target / "release/libbloodsport_rapier.a", dest)
        else:
            shutil.copy(target / WASM / "release/bloodsport_rapier.wasm", out / "solver.wasm")
    if tests:
        subprocess.run(["blood", "test"], cwd=work, check=True)
    flags = (["--emit-header", out / (module + ".h"), "-o", out / ("lib" + module + ".so")]
             if native else ["--target", WASM, "-o", out / (module + ".wasm")])
    subprocess.run(["blood", "build", entry, "--emit", "cdylib", *flags],
                   cwd=work, check=True, stdout=sys.stderr)
    if work != folder:
        shutil.rmtree(work)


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
