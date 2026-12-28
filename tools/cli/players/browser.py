"""Local browser transport shared by explicitly selected playable fixtures."""
from functools import partial
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
from threading import Thread

from playwright.sync_api import sync_playwright


def fingerprint(text):
    raw = hashlib.sha256(text.encode()).digest()
    return dict(lo=int.from_bytes(raw[:8], "little"), hi=int.from_bytes(raw[8:16], "little"))


def play(directory, schema, setup, step, size):
    web = Path(__file__).resolve().parents[3] / "target" / directory / "web"
    request = json.load(sys.stdin)
    if request["start"] or request["snapshot"] is not None:
        sys.exit("browser fixtures support replay from the beginning only")
    if not (web / "index.html").is_file():
        sys.exit(f"build examples/{directory}/build.sh first")
    handler = partial(SimpleHTTPRequestHandler, directory=str(web))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as p:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = p.chromium.launch(executable_path="/usr/bin/chromium", args=[
            "--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
            "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        try:
            page = browser.new_page(viewport={"width": size[0], "height": size[1]}, has_touch=True)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            setup(page)
            previous = fingerprint(schema)
            print(json.dumps(previous), flush=True)
            for index, command in enumerate(request["commands"]):
                values = step(page, json.loads(command))
                if errors:
                    sys.exit(str(errors))
                payload = json.dumps(values, sort_keys=True)
                previous = fingerprint(json.dumps(previous, sort_keys=True) + command)
                row = dict(snapshot=dict(schema=schema, payload=payload),
                           checkpoint=dict(tick=index, input_hash=previous, state_hash=fingerprint(payload)),
                           streams=[dict(stream=key, kind="event", tick=index, payload=json.dumps(value))
                                    for key, value in values.items()])
                print(json.dumps(row), flush=True)
        finally:
            browser.close()
            server.shutdown()
