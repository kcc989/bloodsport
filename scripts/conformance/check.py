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


def native_run(lib, frames, scenario, capacity, stride):
    size = frames * stride
    buf = (c.c_ubyte * (size + 16))()
    c.memset(buf, 165, len(buf))
    count = lib.trace_run(buf, capacity, scenario)
    require(count in (0, frames), "native count")
    require(all(x == 165 for x in buf[count*stride:]), "native output guard")
    return bytes(buf[:count*stride])


def compare(a, b, frames, checks, indexed):
    stride = 504 if indexed else 64
    require(len(a) == len(b) == frames * stride, "packet count")
    maximum = 0
    for tick in range(frames):
        pos = tick * stride
        groups = [(0, 6)]
        exact = [(24, 64)]
        if indexed:
            groups = [(0, 24), (112, 12), (176, 12), (240, 12), (288, 30)]
            exact = [(96, 112), (160, 176), (224, 240), (408, 504)]
            for start, _ in exact[:3]:
                mesh, paint, first, count = struct.unpack_from("<4I", a, pos + start)
                require(mesh == 0 and paint < 3 and first % 3 == 0 and count % 3 == 0
                        and count > 0 and first+count <= 24, f"draw range at {tick}")
            require(max(struct.unpack_from("<24I", a, pos+408)) < 6, f"bad index at {tick}")
        for start, length in groups:
            x, y = (struct.unpack_from(f"<{length}f", data, pos+start) for data in (a, b))
            require(all(map(math.isfinite, x+y)), f"nonfinite value at {tick}")
            error = max(abs(u-v) for u, v in zip(x, y))
            require(error <= 0.001, f"packet disagreement at {tick}: {error}")
            maximum = max(maximum, error)
        for start, end in exact:
            require(a[pos+start:pos+end] == b[pos+start:pos+end], f"record bytes at {tick}")
    for tick, component, low, high in checks:
        valid = 0 <= component < 48 and component % 16 >= 4 if indexed else 0 <= component < 6
        require(0 <= tick < frames and valid, "invalid sample index")
        for packet in (a, b):
            offset = tick*stride + (96 if indexed else 0) + component*4
            value = struct.unpack_from("<f", packet, offset)[0]
            require(low <= value <= high, f"frame {tick} [{component}]={value} outside [{low}, {high}]")
    return maximum


def check_pointer(page, lib):
    require((lib.trace_abi() & 65535) >= 1, "pointer preview requires ABI 1.1")
    lib.trace_pointer.argtypes = [c.c_void_p, c.c_size_t, c.c_int32, c.c_int32, c.c_int32]
    lib.trace_pointer.restype = c.c_uint32
    data = (c.c_ubyte * 80)()
    c.memset(data, 165, 80)
    require(lib.trace_pointer(data, 0, 3, 90, 50) == 0 and
            lib.trace_pointer(data, 1, 4, 90, 50) == 0 and all(x == 165 for x in data),
            "invalid input accepted")
    canvas = page.locator("canvas")
    tested = []
    for x, y, tip in [(323, 130, (323, 130)), (4, 387, (43, 325)), (629, 12, (597, 12))]:
        require(lib.trace_pointer(data, 1, 3, x, y) == 1 and all(v == 165 for v in data[64:]),
                "native preview extent")
        require(struct.unpack_from("<ff", bytes(data)) == tip, "unexpected pointer response")
        canvas.hover(position={"x": x, "y": y})
        page.wait_for_function("v => document.querySelector('output').value === v",
                               arg=f"{x} × {y}", timeout=3000)
        require(page.evaluate("trace.pointer") == list(data[:64]), "preview packet mismatch")
        visible = Image.open(BytesIO(canvas.screenshot())).convert("RGB")
        require(max(visible.getpixel((tip[0], tip[1]+35))) > 90, "missing preview triangle")
        tested.append(tip)
    return tested


def check(project):
    web = project / "web"
    config = json.loads((web / "conformance.json").read_text())
    indexed = config.get("profile") == "indexed"
    stride = 504 if indexed else 64
    frames = config["frames"]
    cases = config["scenarios"]
    require(type(frames) is int and 1 <= frames <= 4096 and 1 <= len(cases) <= 32, "invalid dimensions")
    lock = json.loads((project / "sdk/sdk.lock.json").read_text())
    subprocess.run(["sha256sum", "--quiet", "-c", "SHA256SUMS"], cwd=project / "sdk", check=True)
    lib = c.CDLL(str(project / "libtrace.so"))
    require(lib.trace_abi() >> 16 == (2 if indexed else 1), "native ABI")
    if indexed:
        require(lib.trace_size() == stride, "native stride")
    lib.trace_run.argtypes = [c.c_void_p, c.c_size_t, c.c_uint32]
    lib.trace_run.restype = c.c_uint32
    report = dict(app=config["name"], revision=lock["revision"], archive=lock["archive_sha256"],
                  frames=frames, scenarios=[], sha256={})
    paths = ["libtrace.so", "web/app.wasm", "web/conformance.json", "sdk/sdk.lock.json",
             "capture", "web/index.html", "trace.h"]
    paths.extend(["web/indexed.js", "web/list.js", "web/list.wgsl"] if indexed else
                 ["web/triangle.js", "web/geometry.wgsl.inc"])
    if "physics" in config["packages"]:
        paths.append("web/solver.wasm")
    renderer = (["indexed", "640", "400", "web/list.wgsl"] if indexed else
                ["triangle", "640", "400", "web/geometry.wgsl.inc"])
    for path in paths:
        report["sha256"][path] = hashlib.sha256((project / path).read_bytes()).hexdigest()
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
            native = native_run(lib, frames, i, capacity, stride)
            wasm = page.evaluate("([i,cap]) => Array.from(trace.run(i,cap) || [])", [i, capacity])
            return native, bytes(wasm)

        require(run(0, frames-1) == (b"", b""), "short capacity accepted")
        require(run(len(cases), frames) == (b"", b""), "invalid scenario accepted")
        for i, case in enumerate(cases):
            native, wasm = run(i, frames)
            require((native, wasm) == run(i, frames), "non-repeatable trace")
            delta = compare(native, wasm, frames, case["expect"], indexed)
            tick = case["capture"]
            require(0 <= tick < frames, "invalid capture tick")
            page.evaluate("i => trace.select(i)", i)
            page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
            png = page.locator("canvas").screenshot()
            (project / f"browser-{i}.png").write_bytes(png)
            visible = Image.open(BytesIO(png)).convert("RGB")
            if indexed:
                reset = page.get_by_role("button", name="Recreate device")
                reset.click()
                page.wait_for_selector(f'button[data-recoveries="{i+1}"]', timeout=15000)
                require(reset.get_attribute("data-reason") == "destroyed", "unexpected loss reason")
                restored = Image.open(BytesIO(page.locator("canvas").screenshot())).convert("RGB")
                require(restored.tobytes() == visible.tobytes(), "browser recreation changed image")
            capture = subprocess.check_output([project / "capture", *renderer, "native.rgba"], cwd=project, timeout=60,
                                              input=native[tick*stride:(tick+1)*stride])
            report["native_adapter"] = capture.decode().splitlines()[:2]
            gpu = Image.frombytes("RGBA", (640, 400), (project / "native.rgba").read_bytes()).convert("RGB")
            gpu.save(project / f"native-{i}.png")
            require(visible.size == gpu.size and visible.getcolors(maxcolors=3 if indexed else 16) is None, "missing or flat canvas")
            rgb = max(high for _, high in ImageChops.difference(gpu, visible).getextrema())
            require(rgb <= 1, f"GPU mismatch at scenario {i}, tick {tick}: {rgb}")
            report["scenarios"].append(dict(label=case["label"], tick=tick, max_rgb=rgb,
                **({"max_float": delta, "recreated": True} if indexed else {"max_xy": delta}),
                native=hashlib.sha256(native).hexdigest(), wasm=hashlib.sha256(wasm).hexdigest()))
        if config.get("pointer"):
            report["pointer_tips"] = check_pointer(page, lib)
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
