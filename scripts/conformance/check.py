"""Compare one trusted trace project's CPU records and offscreen/WebGPU frames."""
import argparse
import ctypes as c
from functools import partial
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import math
import os
from pathlib import Path
import struct
import subprocess
from threading import Thread

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright


def require(test, message):
    if not test:
        raise ValueError(message)


def native_run(lib, frames, scenario, capacity):
    size = frames * 64
    buf = (c.c_ubyte * (size + 16))()
    c.memset(buf, 165, len(buf))
    count = lib.trace_run(buf, capacity, scenario)
    require(count in (0, frames), "native count")
    require(all(x == 165 for x in buf[count*64:]), "native output guard")
    return bytes(buf[:count*64])


def compare(a, b, frames, checks):
    require(len(a) == len(b) == frames * 64, "packet count")
    maximum = 0
    for tick in range(frames):
        pos = tick * 64
        x = struct.unpack_from("<6f", a, pos)
        y = struct.unpack_from("<6f", b, pos)
        require(all(map(math.isfinite, x+y)), f"nonfinite coordinate at {tick}")
        error = max(abs(u-v) for u, v in zip(x, y))
        require(error <= 0.001, f"position disagreement at {tick}: {error}")
        maximum = max(maximum, error)
        require(a[pos+24:pos+64] == b[pos+24:pos+64], f"ink or reserved bytes at {tick}")
    for tick, component, low, high in checks:
        require(0 <= tick < frames and 0 <= component < 6, "invalid sample index")
        for packet in (a, b):
            value = struct.unpack_from("<f", packet, tick*64 + component*4)[0]
            require(low <= value <= high, f"frame {tick} XY[{component}]={value} outside [{low}, {high}]")
    return maximum


def check(project):
    web = project / "web"
    config = json.loads((web / "conformance.json").read_text())
    frames = config["frames"]
    cases = config["scenarios"]
    require(type(frames) is int and 1 <= frames <= 4096 and 1 <= len(cases) <= 32, "invalid dimensions")
    lock = json.loads((project / "sdk/sdk.lock.json").read_text())
    subprocess.run(["sha256sum", "--quiet", "-c", "SHA256SUMS"], cwd=project / "sdk", check=True)
    lib = c.CDLL(str(project / "libtrace.so"))
    require(lib.trace_abi() >> 16 == 1, "native ABI")
    lib.trace_run.argtypes = [c.c_void_p, c.c_size_t, c.c_uint32]
    lib.trace_run.restype = c.c_uint32
    report = dict(app=config["name"], revision=lock["revision"], archive=lock["archive_sha256"],
                  frames=frames, scenarios=[], sha256={})
    paths = ["libtrace.so", "web/app.wasm", "web/conformance.json", "sdk/sdk.lock.json",
             "capture", "web/index.html", "web/triangle.js", "web/geometry.wgsl.inc"]
    if "physics" in config["packages"]:
        paths.append("web/solver.wasm")
    for path in paths:
        report["sha256"][path] = hashlib.sha256((project / path).read_bytes()).hexdigest()
    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = str(Path(env["WGPU_HOME"]) / "lib") + ":" + env.get("LD_LIBRARY_PATH", "")
    handler = partial(SimpleHTTPRequestHandler, directory=web)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
            args=["--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
                  "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        page = browser.new_page(viewport={"width": 840, "height": 660})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        page.wait_for_function("() => !!window.trace", timeout=15000)
        report.update(browser=browser.version, adapter=page.evaluate("trace.adapter"))

        def run(i, capacity):
            native = native_run(lib, frames, i, capacity)
            wasm = page.evaluate("([i,cap]) => Array.from(trace.run(i,cap) || [])", [i, capacity])
            return native, bytes(wasm)

        require(run(0, frames-1) == (b"", b""), "short capacity accepted")
        require(run(len(cases), frames) == (b"", b""), "invalid scenario accepted")
        for i, case in enumerate(cases):
            native, wasm = run(i, frames)
            require((native, wasm) == run(i, frames), "non-repeatable trace")
            delta = compare(native, wasm, frames, case["expect"])
            tick = case["capture"]
            require(0 <= tick < frames, "invalid capture tick")
            page.evaluate("i => trace.select(i)", i)
            page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
            png = page.locator("canvas").screenshot()
            (project / f"browser-{i}.png").write_bytes(png)
            visible = Image.open(BytesIO(png)).convert("RGB")
            capture = subprocess.check_output([project / "capture"], cwd=project, env=env, timeout=30,
                                              input=native[tick*64:tick*64+64])
            report["native_adapter"] = capture.decode().strip().splitlines()
            gpu = Image.frombytes("RGBA", (640, 400), (project / "native.rgba").read_bytes()).convert("RGB")
            gpu.save(project / f"native-{i}.png")
            require(visible.size == gpu.size and visible.getcolors(maxcolors=16) is None, "missing or flat canvas")
            rgb = max(high for _, high in ImageChops.difference(gpu, visible).getextrema())
            require(rgb <= 1, f"GPU mismatch at scenario {i}, tick {tick}: {rgb}")
            report["scenarios"].append(dict(label=case["label"], tick=tick, max_xy=delta, max_rgb=rgb,
                native=hashlib.sha256(native).hexdigest(), wasm=hashlib.sha256(wasm).hexdigest()))
        page.locator("select").select_option("0")
        page.get_by_role("button", name="Play").click()
        page.wait_for_function("() => document.querySelector('button').textContent === 'Play'",
                               timeout=5000 + frames * 20)
        require(page.locator("input").input_value() == str(frames-1), "incomplete playback")
        require(not errors, errors)
        browser.close()
        server.shutdown()
    (project / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    check(parser.parse_args().project.resolve())
