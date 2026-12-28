"""Time-bounded Signal Field resource lifecycle check for Chromium on Linux."""
import argparse
from functools import partial
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from pathlib import Path
from threading import Thread
import time

from PIL import Image
from playwright.sync_api import sync_playwright


TRACK = """{
  const live = new Set();
  const counts = {buffers:0, textures:0, submissions:0};
  for (const [name, type, kind] of [["createBuffer",GPUBuffer,"buffers"],
                                    ["createTexture",GPUTexture,"textures"]]) {
    const make = GPUDevice.prototype[name], close = type.prototype.destroy;
    GPUDevice.prototype[name] = function(...args) {
      window.queue = this.queue;
      const resource = make.apply(this,args);
      live.add(resource);
      counts[kind]++;
      return resource;
    };
    type.prototype.destroy = function(...args) {
      if (!live.delete(this)) throw Error("Unexpected or duplicate destroy");
      return close.apply(this,args);
    };
  }
  const submit = GPUQueue.prototype.submit;
  GPUQueue.prototype.submit = function(...args) {
    counts.submissions++;
    return submit.apply(this,args);
  };
  window.measure = async () => {
    await window.queue.onSubmittedWorkDone();
    return {...counts,live:live.size,heap:performance.memory.usedJSHeapSize,
            status:document.querySelector("output").textContent};
  };
}"""


def check(web, seconds, output, native):
    if not 1 <= seconds <= 3600:
        raise ValueError("duration must be 1 to 3600 seconds")
    expected = json.loads(native.read_text())["rgba"]["first"] if native else None
    if native and (not isinstance(expected, str) or len(expected) != 64):
        raise ValueError("missing native first-frame digest")
    if output.exists() or output.is_symlink():
        raise ValueError("expected a new report path")
    handler = partial(SimpleHTTPRequestHandler, directory=str(web))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path="/usr/bin/chromium", args=[
            "--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
            "--use-angle=vulkan", "--enable-unsafe-swiftshader", "--enable-precise-memory-info"])
        page = browser.new_page(viewport={"width": 800, "height": 540})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
        page.add_init_script(TRACK)
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        page.get_by_text("Generation 0 · 8 resources", exact=False).wait_for(timeout=15000)
        adapter = page.evaluate("async () => (await navigator.gpu.requestAdapter()).info.architecture")
        report = dict(browser=browser.version, adapter=adapter, seconds=seconds, samples=[],
                      wasm=hashlib.sha256((web / "field.wasm").read_bytes()).hexdigest())
        if expected:
            report["native_first_rgba"] = expected
        start = time.monotonic()
        generation = 0
        while True:
            if generation:
                page.evaluate("document.querySelector('#rebuild').click()")
            active = page.evaluate("measure()")
            count = generation + 1
            if (active["live"] != 3 or active["submissions"] != count or
                    active["buffers"] != count*2 or active["textures"] != count or
                    active["status"] != f"Generation {generation} · 8 resources · 140, 100"):
                raise RuntimeError((active, errors))
            elapsed = time.monotonic() - start
            sample = generation % 30 == 0 or elapsed >= seconds
            if sample:
                screenshot = page.locator("canvas").screenshot()
                digest = hashlib.sha256(screenshot).hexdigest()
                if expected:
                    rgba = Image.open(BytesIO(screenshot)).convert("RGBA")
                    if rgba.size != (640, 384) or hashlib.sha256(rgba.tobytes()).hexdigest() != expected:
                        raise RuntimeError("canvas differs from native readback")
                if digest != report.setdefault("canvas", digest):
                    raise RuntimeError("canvas changed after rebuild")
            page.evaluate("document.querySelector('#release').click()")
            released = page.evaluate("measure()")
            if released["live"] or released["status"] != "Released · 0 resources" or errors:
                raise RuntimeError((released, errors))
            if sample:
                report["samples"].append(dict(elapsed=round(elapsed, 3), **released))
                output.write_text(json.dumps(report, indent=2) + "\n")
            if elapsed >= seconds:
                break
            generation += 1
            time.sleep(max(0, 1 - (time.monotonic() - start - elapsed)))
        browser.close()
        server.shutdown()
        print(report["samples"][-1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("web", type=Path)
    parser.add_argument("seconds", type=int)
    parser.add_argument("output", type=Path)
    parser.add_argument("--native", type=Path, help="compare samples to a native_soak.py report")
    args = parser.parse_args()
    check(args.web.resolve(), args.seconds, args.output, args.native)
