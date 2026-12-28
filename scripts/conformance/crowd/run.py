"""Run the benchmark on SwiftShader or on a local Apple GPU with Chrome."""
import argparse
import base64
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import math
import os
from pathlib import Path
import platform
from threading import Thread

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright


PROFILES = json.loads(Path(__file__).with_name("profiles.json").read_text())
# Apple GPUs can shade neighbouring triangles in one 2x2 block. The flat
# normals use screen derivatives, so a few facet edges vary between frames.
APPLE_NOISE = 1 / 1000
# Submitting 200 characters instead of 50 also changes which triangles share
# a block. The GPU input hashes make this comparison exact, not the pixels.
APPLE_SUBMISSION = 1 / 100
CALLS = {"scalar": 201, "spatial": 152, "bulk": 52, "vectors": 126}


class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        super().end_headers()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def changed(left, right):
    """Count pixels where any channel differs."""
    require(left.size == right.size and left.mode == right.mode, "different image formats")
    channels = ImageChops.difference(left, right).split()
    high = channels[0]
    for channel in channels[1:]:
        high = ImageChops.lighter(high, channel)
    return sum(high.histogram()[1:])


def noise_limit(image, apple, share=APPLE_NOISE):
    return int(image.width * image.height * share) if apple else 0


def summarize(report, frames, apple, quality="reference", mode="scalar", scene="original"):
    rows = report["samples"]
    require(report["count"] == len(rows) == frames, "incomplete run")
    require(report.get("quality", "reference") == quality
            and all(report[k] == v for k, v in PROFILES[quality].items()), "wrong quality")
    require(report.get("mode", "scalar") == mode, "wrong solver mode")
    scaled = scene != "original"
    require(report.get("scene", "original") == scene and report.get("bodies", 50) == (200 if scaled else 50)
            and (not scaled or (mode == "bulk" and scene in ("all", "compact", "tiered"))), "wrong scene")
    active = 200 if scene == "all" else 50
    adapter = report["adapter"]
    if apple:
        require(adapter["vendor"].lower() == "apple" and not adapter.get("isFallbackAdapter"),
                "non-Apple GPU")
    else:
        require(adapter["architecture"] == "swiftshader", "software backend not verified")
    for row in rows:
        require(all(math.isfinite(x) and x >= 0 for x in row.values()), "invalid measurement")
        if scaled:
            require(row["active"] == active and abs(row["selection_ms"] + row["palette_ms"] - row["pose_ms"]) < 1e-6,
                    "wrong submission count or pose time")
        require(row["solver_calls"] == (202 if scaled else CALLS[mode]) and row["writes"] == 3
                and row["bytes"] == 176 + active * 41 * 48,
                "unexpected bridge or upload count")
    summary = {}
    for name in rows[0]:
        values = sorted(row[name] for row in rows)
        summary[name] = {key: round(values[math.ceil(len(rows)*q)-1], 5)
                         for key, q in [("p50", .5), ("p95", .95), ("max", 1)]}
    for name in ("skin_ms", "shadow_ms", "color_ms"):
        require(summary[name]["max"] > 0, "missing pass timestamps")
    return summary


def run(folder, frames, apple, output, quality, mode, scene="original"):
    require(3 <= frames <= 1100, "frames must be 3–1100")
    if apple:
        require((platform.system(), platform.machine()) == ("Darwin", "arm64"),
                "Apple profile requires local arm64 macOS")
    build = json.loads((folder / "build.json").read_text())
    web = folder / "web"
    require({p.name: sha256(p.read_bytes()).hexdigest() for p in web.iterdir()} == build["sha256"],
            "web artifacts changed since build")
    output.mkdir()
    handler = partial(Handler, directory=str(web))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        if apple:
            browser = pw.chromium.launch(channel="chrome", headless=False)
        else:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
                args=["--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
                      "--use-angle=vulkan", "--enable-unsafe-swiftshader"])
        page = browser.new_page(viewport={"width": 1440, "height": 960})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        url = f"http://127.0.0.1:{server.server_port}/?frames={frames}&quality={quality}&mode={mode}&scene={scene}"
        page.goto(url + ("&apple" if apple else ""))
        page.evaluate("""() => { window.done.then(
            result => { window.result = result; }, error => { window.error = String(error); }); }""")
        page.wait_for_function("window.result || window.error", timeout=600_000)
        if page.evaluate("window.error"):
            raise RuntimeError(page.evaluate("window.error"))
        result = page.evaluate("window.result")
        require(not errors, str(errors))
        report = result["report"]
        report.update(browser=browser.version, system=platform.platform(), build=build)
        browser.close()
        server.shutdown()
    report["summary"] = summarize(report, frames, apple, quality, mode, scene)
    state = base64.b64decode(result["save"], validate=True)
    require(state.startswith(b"BSPORT\0"), "missing Rapier save")
    (output / "state.bin").write_bytes(state)
    report["state_sha256"] = sha256(state).hexdigest()
    require(len(report["inputs_sha256"]) == 2, "missing GPU input fingerprints")
    images = []
    for name, data in zip(["start.png", "end.png"], result["captures"], strict=True):
        png = base64.b64decode(data.split(",", 1)[1], validate=True)
        image = Image.open(io.BytesIO(png)).convert("RGB")
        require(image.size == (report["width"], report["height"]) and image.getcolors(32) is None,
                "empty capture or unexpected image")
        images.append(image)
        (output / name).write_bytes(png)
    diff = ImageChops.difference(*images).convert("L")
    report["changed_pixels"] = sum(diff.histogram()[8:])
    require(report["changed_pixels"] > 10000, "motion missing")
    (output / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(mode, quality, json.dumps(report["summary"], indent=2))
    return report


def compare(folder, frames, apple, output, quality):
    output.mkdir()
    reports = {mode: run(folder, frames, apple, output / mode, quality, mode) for mode in CALLS}
    scalar = reports["scalar"]
    save = (output / "scalar/state.bin").read_bytes()
    noise = {}
    for mode, other in reports.items():
        if mode == "scalar":
            continue
        for key in ("adapter", "browser", "build", "warmup", "count", "quality", "inputs_sha256"):
            require(scalar[key] == other[key], "inconsistent " + key)
        require(save == (output / mode / "state.bin").read_bytes(), "different final solver state")
        for name in ("start.png", "end.png"):
            with Image.open(output / "scalar" / name) as left, Image.open(output / mode / name) as right:
                count = changed(left.convert("RGBA"), right.convert("RGBA"))
                limit = noise_limit(left, apple)
                require(count <= limit, f"{count} different pixels in {mode}/{name}, limit {limit}")
                noise.setdefault(mode, {})[name] = count
    result = {key: scalar[key] for key in ("build", "adapter", "browser", "system", "quality",
              "count", "warmup", "changed_pixels", "state_sha256", "inputs_sha256")}
    result.update(state_bytes=len(save), pixels_from_scalar=noise, **{k: r["summary"] for k, r in reports.items()})
    (output / "comparison.json").write_text(json.dumps(result, indent=2) + "\n")
    print("Identical GPU inputs and final solver bytes", result["state_sha256"])
    print("Pixels that differ from scalar", json.dumps(noise))


def selection(folder, frames, apple, output, quality):
    output.mkdir()
    scenes = ("all", "compact", "tiered")
    reports = {s: run(folder, frames, apple, output / s, quality, "bulk", s) for s in scenes}
    baseline = reports["all"]
    result = {k: baseline[k] for k in ("build", "adapter", "browser", "system", "quality",
              "count", "warmup", "state_sha256", "bodies", "vertices", "triangles", "joints")}
    for scene, report in reports.items():
        for key, value in result.items():
            require(value == report[key], "inconsistent " + key)
        require((output / "all/state.bin").read_bytes() == (output / scene / "state.bin").read_bytes(),
                "different solver save")
        for before, after in zip(baseline["inputs_sha256"], report["inputs_sha256"], strict=True):
            require((before != after) == (scene == "tiered"), "unexpected GPU inputs in " + scene)
    for scene, report in reports.items():
        delta = {}
        for name in ("start.png", "end.png"):
            with Image.open(output / "all" / name) as a, Image.open(output / scene / name) as b:
                count = changed(a.convert("RGB"), b.convert("RGB"))
                if scene == "tiered":
                    require(count > 0, "tiered capture did not change")
                else:
                    limit = noise_limit(a, apple, APPLE_SUBMISSION)
                    require(count <= limit, f"{count} different pixels in {scene}/{name}, limit {limit}")
                delta[name] = count
        totals = {k: sum(row[k] for row in report["samples"]) for k in
                  ("blood_allocs", "rust_requests", "buffers", "textures", "bytes", "wasm_growth")}
        result[scene] = dict(summary=report["summary"], totals=totals, changed_pixels=delta,
                             inputs_sha256=report["inputs_sha256"])
    (output / "selection.json").write_text(json.dumps(result, indent=2) + "\n")
    print("200 bodies, identical solver state and full-rate GPU inputs", result["state_sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--frames", type=int, default=60)
    parser.add_argument("--apple", action="store_true")
    parser.add_argument("--quality", choices=PROFILES, default="reference")
    parser.add_argument("--mode", choices=[*CALLS, "compare"], default="scalar")
    parser.add_argument("--selection", action="store_true", help="compare 200-body submission policies using bulk reads")
    args = parser.parse_args()
    params = (args.folder.resolve(), args.frames, args.apple, args.output.resolve(), args.quality)
    if args.selection:
        if args.mode != "bulk":
            parser.error("--selection requires --mode bulk")
        selection(*params)
    elif args.mode == "compare":
        compare(*params)
    else:
        run(*params, args.mode)
