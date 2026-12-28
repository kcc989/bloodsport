"""Run the installed benchmark twice, changing only the camera."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import base64
import json
import os
from pathlib import Path
from threading import Thread

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

out = Path(__file__).resolve().parents[2] / "target/relay"
handler = partial(SimpleHTTPRequestHandler, directory=str(out / "web"))
with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as p:
    Thread(target=server.serve_forever, daemon=True).start()
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"), args=[
        "--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
        "--use-angle=vulkan", "--enable-unsafe-swiftshader"])
    try:
        page = browser.new_page(viewport={"width": 800, "height": 720})
        errors = []
        page.on("pageerror", lambda e: (errors.append(str(e)), print(e)))
        page.on("console", lambda m: print(m.text) if m.type == "error" else None)
        page.add_init_script("""{
          window.resources = {};
          for (const type of ["Buffer","Texture"]) {
            const method = "create"+type, create = GPUDevice.prototype[method];
            const proto = window["GPU"+type].prototype, destroy = proto.destroy;
            const ids = new WeakSet();
            const stat = resources[type] = {made:0,closed:0};
            GPUDevice.prototype[method] = function(...args) {
              const value = create.apply(this,args);
              ids.add(value); stat.made++; return value;
            };
            proto.destroy = function() {
              if (ids.delete(this)) stat.closed++;
              return destroy.call(this);
            };
          }
        }""")
        page.goto(f"http://127.0.0.1:{server.server_port}/pressure.html")
        page.get_by_text("Ready", exact=True).wait_for()
        results = []
        for index, status in enumerate(["Complete", "Matched"]):
            if index:
                page.keyboard.press("ArrowRight")
            page.keyboard.press("Space")
            page.wait_for_function("""status => [status,'Failed'].includes(
                document.querySelector('output').textContent)""", arg=status, timeout=120000)
            assert page.text_content("output") == status and not errors, errors
            run = page.evaluate("window.result")
            run["resources"] = page.evaluate("window.resources")
            print(run["resources"], run["cues"], run["peaks"], run["trace"])
            for stats in run["resources"].values():
                assert stats["made"] == stats["closed"] > 0
            assert len(run["cues"]) >= 2 and all(0 < v <= 1 for v in run["peaks"])
            assert run["count"] == 50 and len(run["points"]) > 2
            rows = run["samples"]
            assert len(rows) == 60
            assert min(row["pairs"] for row in rows) >= 50
            if index:
                # The world grows its arrays during the first run only.
                assert max(row["growth"] for row in rows) == 0
            assert min(row["planted"] for row in rows) == 45
            assert rows[-1]["planted"] == 50 and sum(row["starts"] for row in rows) == 5
            assert max(row["error"] for row in rows) < 1e-5
            assert min(row["grounded"] for row in rows) >= 40
            run["p95"] = {key: sorted(r[key] for r in rows)[56] for key in rows[0]}
            print(run["p95"])
            results.append(run)
            (out / f"pressure-{index}.png").write_bytes(base64.b64decode(page.evaluate("window.snapshot").split(",")[1]))
        a, b = results
        assert a["trace"] == b["trace"] and a["angle"] != b["angle"]
        with Image.open(out/"pressure-0.png") as left, Image.open(out/"pressure-1.png") as right:
            for image in [left, right]:
                # The robot's orange body panels are absent from the blue floor.
                assert sum(r>180 and 80<g<200 and b<110 for r,g,b in image.convert("RGB").get_flattened_data()) > 500
            assert ImageChops.difference(left.convert("RGB"),right.convert("RGB")).getbbox()
        record = dict(browser=browser.version, backend="SwiftShader",
                      abi=json.loads((out/"abi.json").read_text()), runs=results)
        (out/"pressure.json").write_text(json.dumps(record, indent=2)+"\n")
    finally:
        browser.close()
        server.shutdown()
