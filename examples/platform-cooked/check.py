"""Serve only executable code. Feed the same private fixture to both clients."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
import shutil
import tempfile
import subprocess
import sys

from playwright.sync_api import sync_playwright

work, source = map(Path, sys.argv[1:])
scratch = tempfile.TemporaryDirectory()
assets = Path(scratch.name)
for name in ("manifest.json", "mesh.bmas", "clip.bmas"):
    shutil.copyfile(source / name, assets / name)
expected = "10280 vertices · 17 joints · 18 tracks"
files = [assets / name for name in ("manifest.json", "mesh.bmas", "clip.bmas")]


def native(restart=False, error=None):
    run = subprocess.run([work / "reader"], cwd=assets, input="restart" if restart else "",
                         capture_output=True, text=True, timeout=15)
    if error:
        assert run.returncode and run.stdout.strip() == f"Load failed ({error})", run
    else:
        assert run.returncode == 0, run
        assert run.stdout.strip() == ("Cancelled and restarted\n" if restart else "") + expected
    print("Native", run.stdout.strip())


native()
native(restart=True)
handler = partial(SimpleHTTPRequestHandler, directory=str(work / "public"))
with ThreadingHTTPServer(("127.0.0.1", 0), handler) as http, sync_playwright() as p:
    Thread(target=http.serve_forever, daemon=True).start()
    render = os.getenv("COOKED_RENDER") == "1"
    flags = ["--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
             "--use-angle=vulkan", "--enable-unsafe-swiftshader"] if render else []
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"), args=flags)
    page = browser.new_page()
    page.set_default_timeout(8000)
    errors, requests = [], []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("console", lambda msg: print(msg.text) if msg.type == "error" else None)
    page.on("request", lambda req: requests.append(req.url))
    origin = f"http://127.0.0.1:{http.server_port}/"
    if not render:
        page.add_init_script("Object.defineProperty(navigator,'gpu',{value:undefined})")
    page.goto(origin)
    field = page.locator("#files")

    def select():
        field.set_input_files([])
        field.set_input_files(files)
        page.get_by_text("Ready", exact=True).wait_for()

    def expect(message):
        page.get_by_text(message, exact=True).wait_for()
        print("Chromium", browser.version, message)

    select()
    # React to the first progress update in the same task. No mock reader.
    page.evaluate("""() => {
        const progress = document.querySelector("progress");
        const observer = new MutationObserver(() => {
            if (progress.value > 0) {
                observer.disconnect();
                document.querySelector("#cancel").click();
            }
        });
        observer.observe(progress, {attributes:true});
    }""")
    page.locator("#load").click()
    expect("Cancelled")
    assert page.locator("progress").evaluate("p => p.value === 65536 && p.value < p.max")
    page.get_by_role("button", name="Restart").click()
    expect(expected)
    assert page.locator("progress").evaluate("p => p.value === p.max")
    if render:
        from base64 import b64decode
        from io import BytesIO
        from PIL import Image, ImageChops

        canvas = page.locator("canvas")
        canvas.wait_for()

        def capture():
            encoded = canvas.evaluate("c => c.toDataURL().split(',')[1]")
            image = Image.open(BytesIO(b64decode(encoded))).convert("RGB")
            assert len(image.getcolors(1000000)) > 30
            return image

        def motion():
            first = capture()
            for _ in range(3):
                page.wait_for_timeout(300)
                delta = ImageChops.difference(first, capture()).convert("L").histogram()
                if sum(delta[16:]) > 300:
                    print("WebGPU moving pixels", sum(delta[16:]))
                    return
            raise AssertionError("Stationary canvas")

        page.wait_for_function("Number(document.querySelector('canvas').dataset.frames) > 3")
        motion()
        page.get_by_role("button", name="Replay orbit").click()
        # Cancel a second load after several frames while the old mesh draws.
        page.evaluate("""() => {
            const canvas = document.querySelector("canvas");
            const start = Number(canvas.dataset.frames);
            const progress = document.querySelector("progress");
            const observer = new MutationObserver(() => {
                if (progress.value > 0 && progress.value < progress.max &&
                    Number(canvas.dataset.frames) >= start+4) {
                    observer.disconnect();
                    document.querySelector("#cancel").click();
                }
            });
            observer.observe(progress, {attributes:true});
            document.querySelector("#load").click();
        }""")
        expect("Cancelled")
        motion()
        page.locator("#load").click()
        expect(expected)

    unavailable = browser.new_page()
    unavailable.add_init_script("delete WebAssembly.Suspending")
    unavailable.goto(origin)
    unavailable.get_by_text("This example needs WebAssembly JS Promise Integration.", exact=True).wait_for(timeout=4000)
    assert unavailable.locator("#files").is_disabled()
    unavailable.close()
    clip = files[2]
    data = clip.read_bytes()
    for content, code, message in [(data[:-1], -3, "Incomplete file"),
                                   (data + b"x", -9, "File exceeds declared size"),
                                   (bytes([data[0] ^ 1])+data[1:], -10, "Content mismatch")]:
        clip.write_bytes(content)
        native(error=code)
        select()
        page.locator("#load").click()
        expect(message)
    clip.write_bytes(data)
    select()
    page.locator("#load").click()
    expect(expected)
    assert not errors, errors
    assert set(requests) <= {origin + name for name in ("", "inspect.js", "host.js", "reader.wasm", "preview.js", "list.wgsl", "list.js", "favicon.ico")}, requests
    browser.close()
    http.shutdown()
