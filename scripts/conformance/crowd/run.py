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


class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        super().end_headers()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def summarize(report, frames, apple):
    rows = report["samples"]
    require(report["count"] == len(rows) == frames, "incomplete run")
    require((report["width"], report["height"], report["shadow"]) == (2560, 1440, 1024),
            "wrong resolution")
    adapter = report["adapter"]
    if apple:
        require(adapter["vendor"].lower() == "apple" and not adapter.get("isFallbackAdapter"),
                "non-Apple GPU")
    else:
        require(adapter["architecture"] == "swiftshader", "software backend not verified")
    for row in rows:
        require(all(math.isfinite(x) and x >= 0 for x in row.values()), "invalid measurement")
        require(row["solver_calls"] == 201 and row["writes"] == 3 and row["bytes"] == 98576,
                "unexpected bridge or upload count")
    summary = {}
    for name in rows[0]:
        values = sorted(row[name] for row in rows)
        summary[name] = {key: round(values[math.ceil(len(rows)*q)-1], 5)
                         for key, q in [("p50", .5), ("p95", .95), ("max", 1)]}
    for name in ("skin_ms", "shadow_ms", "color_ms"):
        require(summary[name]["max"] > 0, "missing pass timestamps")
    return summary


def run(folder, frames, apple, output):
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
        url = f"http://127.0.0.1:{server.server_port}/?frames={frames}"
        page.goto(url + ("&apple" if apple else ""))
        page.evaluate("""() => window.done.then(
            result => { window.result = result; }, error => { window.error = String(error); }) && true""")
        page.wait_for_function("window.result || window.error", timeout=600_000)
        if page.evaluate("window.error"):
            raise RuntimeError(page.evaluate("window.error"))
        result = page.evaluate("window.result")
        require(not errors, str(errors))
        report = result["report"]
        report.update(browser=browser.version, system=platform.platform(), build=build)
        browser.close()
        server.shutdown()
    report["summary"] = summarize(report, frames, apple)
    images = []
    for name, data in zip(["start.png", "end.png"], result["captures"], strict=True):
        png = base64.b64decode(data.split(",", 1)[1], validate=True)
        image = Image.open(io.BytesIO(png)).convert("RGB")
        require(image.size == (2560, 1440) and image.getcolors(32) is None,
                "empty capture or unexpected image")
        images.append(image)
        (output / name).write_bytes(png)
    diff = ImageChops.difference(*images).convert("L")
    report["changed_pixels"] = sum(diff.histogram()[8:])
    require(report["changed_pixels"] > 10000, "motion missing")
    (output / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--frames", type=int, default=60)
    parser.add_argument("--apple", action="store_true")
    args = parser.parse_args()
    run(args.folder.resolve(), args.frames, args.apple, args.output.resolve())
