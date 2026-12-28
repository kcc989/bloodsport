"""Local browser transport shared by explicitly selected playable fixtures."""
from functools import partial
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
from threading import Thread

from playwright.sync_api import sync_playwright

from transport import emit


def play(directory, schema, setup, step, size, entry="index.html", provenance=None, interactive=False):
    web = Path(__file__).resolve().parents[3] / "target" / directory / "web"
    if interactive and sys.argv[1:] == ["--interactive"]:
        request = dict(start=0, snapshot=None, commands=(line.strip() for line in sys.stdin))
    else:
        request = json.load(sys.stdin)
    if callable(schema):
        schema = schema(request)
    if request["start"] or request["snapshot"] is not None:
        sys.exit("browser fixtures support replay from the beginning only")
    if not (web / entry).is_file():
        sys.exit(f"missing {entry}, see tools/cli/players/README.md for build instructions")
    handler = partial(SimpleHTTPRequestHandler, directory=str(web))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as p:
        Thread(target=server.serve_forever, daemon=True).start()
        # A stale desktop DISPLAY can block headless WebGPU initialization.
        env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "XAUTHORITY")}
        browser = p.chromium.launch(env=env, executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"), args=[
            "--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
            "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        try:
            page = browser.new_page(viewport={"width": size[0], "height": size[1]}, has_touch=True)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"http://127.0.0.1:{server.server_port}/{entry}")
            setup(page)
            def observe(command):
                values = step(page, command)
                if errors:
                    sys.exit(str(errors))
                if isinstance(values, tuple):
                    return values  # Player captured the same frame used for the observation.
                return values, lambda path: page.screenshot(path=path, timeout=5000)

            emit(schema, request, observe, provenance(browser.version) if provenance else None)
        finally:
            browser.close()
            server.shutdown()
