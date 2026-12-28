"""Trusted local checkpoint replay for the generated launch scene, within one exact build."""
import asyncio
import base64
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
from threading import Thread

from adapters import canonical
from diagnose import digest, write
import explorer
import diagnostics
from portable_build import WASM
from host_diagnosis import DRIVER
import parity
import portable
import projects

FORMAT = "bloodsport.rewind.1"
LIMIT = 1048576
WEB_FILES = ("index.html", "controls.js", "host.js", "scene.wasm", "solver.wasm", "triangle.js", "geometry.wgsl.inc")
FILES = ("solver.bin", "state.json", "inputs.json", "observations.json")


def verify_receipt(build, backend, config):
    """Check only fixed local paths. A receipt detects drift, not malicious builds."""
    native = backend == "native"
    target = platform.machine() + "-linux" if native else WASM
    path = build / "solver-build.json"
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
            raise ValueError("expected a local solver-build.json")
        data = json.loads(path.read_bytes())
        if not isinstance(data, dict) or not {"target", "kit", "application", "solver"} <= data.keys():
            raise ValueError("solver-build.json requires target, kit, application and solver fields")
        if data["target"] != target or data["kit"] != config["kit"]:
            raise ValueError("solver-build.json target or source kit differs")
        for role, name in (("application", "libscene.so" if native else "scene.wasm"),
                           ("solver", "libbloodsport_rapier.a" if native else "solver.wasm")):
            path = build / name
            if (path.is_symlink() or not path.is_file()
                    or data[role] != dict(name=name, sha256=digest(path))):
                raise ValueError(f"{name} missing or differs from solver-build.json")
    except (ValueError, OSError, KeyError, TypeError, RecursionError) as err:
        raise diagnostics.failure("stale_artifact", f"invalid physics build: {err}",
                                  backend=backend, artifact=path.name) from err


def identity(build, backend, config):
    if "kit" in config:
        verify_receipt(build, backend, config)
    paths = ["libscene.so"] if backend == "native" else WEB_FILES
    if (not build.is_dir() or any((build / name).is_symlink() or not (build / name).is_file() for name in paths)
            or backend == "web" and any(p.is_symlink() for p in build.rglob("*"))):
        raise ValueError("expected a regular local launch build")
    host = DRIVER if backend == "native" else Path(explorer.__file__)
    return dict(backend=backend, arch=platform.machine(), os=platform.system(),
                snapshot=config["diagnosis"]["snapshot"], registration_sha256=parity.sha(config),
                host_sha256=digest(host), files_sha256={name: digest(build / name) for name in paths})


def validate(commands):
    explorer.validate_commands(commands)
    if any("input" in cmd for cmd in commands):
        raise ValueError("use registered launch inputs")


def load(folder, expected):
    manifest = folder / "manifest.json"
    if (folder.is_symlink() or manifest.is_symlink() or not manifest.is_file()
            or manifest.stat().st_size > 65536):
        raise ValueError("invalid local save manifest")
    info = json.loads(manifest.read_bytes())
    if info["format"] != FORMAT or info["identity"] != expected:
        raise ValueError("incompatible save protocol, backend, host or build")
    for name in FILES:
        p = folder / name
        if (p.is_symlink() or not p.is_file() or not 0 < p.stat().st_size <= LIMIT
                or digest(p) != info["files_sha256"][name]):
            raise ValueError(f"missing, oversized or changed save file {name}")
    state, commands, rows = [json.loads((folder / name).read_bytes()) for name in FILES[1:]]
    validate(commands)
    at = state["frames"]
    if (type(at) is not int or not 1 <= at < len(commands) or len(rows) != len(commands)
            or type(rows) is not list or not isinstance(rows[at-1], dict)
            or info["resume_from"] != at or state["snapshot"] != expected["snapshot"]
            or type(state["tick"]) is not int or state["tick"] != sum(c["steps"] for c in commands[:at])
            or type(state["held"]) is not int or state["held"] not in (0, 1)
            or type(state["generation"]) is not int or not 0 <= state["generation"] <= at
            or type(state["scale"]) not in (float, int) or not .25 <= state["scale"] <= 1.25
            or any(rows[at-1][k] != state[k] for k in ("tick", "scale", "generation"))):
        raise ValueError("incompatible saved host state")
    state["data"] = base64.b64encode((folder / "solver.bin").read_bytes()).decode()
    return state, commands, rows


async def web(url, contract, commands, at, saved, monitor=None):
    from playwright.async_api import async_playwright
    async with async_playwright() as engine:
        browser = await engine.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
            args=["--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
                  "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        try:
            result = await explorer.trial(browser, url, commands, contract,
                save_at=None if saved else at, restore_at=at if saved else None, saved=saved, monitor=monitor,
                profile=monitor.application.profile if monitor else None)
            if result["failure"] or (saved and result.get("restored") !=
                                     dict(frames=at, snapshot=saved["snapshot"])):
                raise ValueError(f"browser rewind failed: {result['failure']}")
            result.update(browser=browser.version)
            return result
        finally:
            await browser.close()


def execute(backend, build, config, commands, at, saved=None):
    if backend == "web":
        with tempfile.TemporaryDirectory() as stage:
            for name in WEB_FILES:
                shutil.copyfile(build / name, Path(stage) / name)
            return serve(Path(stage), config, commands, at, saved)
    request = dict(library=str(build / "libscene.so"), abi="launch.v1", commands=commands, motion=True,
                   surfaces=[[576, 220]] * len(commands), saved=saved,
                   save_at=None if saved else at, restore_at=at if saved else None)
    result = json.loads(subprocess.check_output([sys.executable, "-I", DRIVER], cwd=build,
                        input=canonical(request).encode(), timeout=30))
    return dict(rows=result) if saved else result


def serve(build, config, commands, at, saved, monitor=None):
    with portable.server(build, 0) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            return asyncio.run(web(f"http://127.0.0.1:{server.server_port}/", config["explorer"],
                                   commands, at, saved, monitor))
        finally:
            server.shutdown()


def run(args):
    config = projects.registration(args.project)
    if (config.get("rewind", {}).get("protocol") != FORMAT or not config.get("solver")
            or config["module"] != "scene" or config["explorer"]["native"] != "launch.v1"):
        raise ValueError("expected a registered launch physics project")
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("choose a new rewind directory")
    if (args.resume and args.at is not None) or (not args.resume and (args.branch or args.at is None)):
        raise ValueError("use --inputs with --at, or --resume with optional --branch")
    build = args.build.resolve(strict=True)
    key = identity(build, args.backend, config)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        if args.resume:
            state, commands, rows = load(args.resume, key)
            at = state["frames"]
        else:
            commands = json.loads(args.inputs.read_bytes())
            validate(commands)
            at = args.at
            if not 1 <= at < len(commands):
                raise ValueError("checkpoint must leave a nonempty prefix and suffix")
            first = execute(args.backend, build, config, commands, at)
            state = first["checkpoint"]
            (out / "solver.bin").write_bytes(base64.b64decode(state.pop("data"), validate=True))
            write(out / "state.json", state)
            write(out / "inputs.json", commands)
            write(out / "observations.json", first["rows"])
            write(out / "manifest.json", dict(format=FORMAT, identity=key, resume_from=at,
                  files_sha256={name: digest(out / name) for name in FILES}))
            state, commands, rows = load(out, key)
        restored = execute(args.backend, build, config, commands, at, state)
        diff = parity.difference(rows[at:], restored["rows"], 0)
        if diff:
            raise ValueError(f"checkpoint suffix differs: {canonical(diff)}")
        report = dict(format=FORMAT, backend=args.backend, resume_from=at, verified_suffix=len(commands)-at,
                      saved_tick=state["tick"], inputs_sha256=parity.sha(commands),
                      manifest_sha256=digest((args.resume or out) / "manifest.json"),
                      host={k: restored[k] for k in ("browser", "renderer") if k in restored})
        if args.branch:
            suffix = json.loads(args.branch.read_bytes())
            validate(suffix)
            alternate = commands[:at] + suffix
            validate(alternate)
            branch = execute(args.backend, build, config, alternate, at, state)["rows"]
            repeat = execute(args.backend, build, config, alternate, at, state)["rows"]
            if canonical(branch) != canonical(repeat):
                raise ValueError("branch differs on repeated restore")
            report.update(branch_inputs_sha256=parity.sha(alternate), branch_length=len(branch),
                          branch_difference=parity.difference(restored["rows"], branch, 0))
            write(out / "branch.json", dict(inputs=alternate, observations=branch))
        if identity(build, args.backend, config) != key:
            raise ValueError("build changed during replay")
        write(out / "replayed.json", restored["rows"])
        write(out / "report.json", report)
        shutil.copytree(out, args.output)
        print(canonical(report))
