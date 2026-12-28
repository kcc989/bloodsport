"""Use a local Playwright route. No HTTP server or browser network access."""
from pathlib import Path
import shutil
import ctypes as c
import os
from playwright.sync_api import sync_playwright

files = {
    "core": "node_modules/@recast-navigation/core/dist/index.mjs",
    "generators": "node_modules/@recast-navigation/generators/dist/index.mjs",
    "wasm": "node_modules/@recast-navigation/wasm/dist/recast-navigation.wasm-compat.js",
    "recipe.mjs": "recipe.mjs",
    "recipe-generator.mjs": "recipe-generator.mjs",
    "host.mjs": "host.mjs",
    "proof.mjs": "proof.mjs",
    "nav.wasm": "nav.wasm",
}
html = """<script type="importmap">{"imports":{
  "recast-navigation":"/core",
  "@recast-navigation/core":"/core",
  "@recast-navigation/generators":"/generators",
  "@recast-navigation/wasm":"/wasm"
}}</script>"""


def serve(route):
    name = route.request.url.removeprefix("https://nav.test/")
    if not name:
        route.fulfill(body=html, content_type="text/html")
    elif name in files:
        mime = "application/wasm" if name == "nav.wasm" else "text/javascript"
        route.fulfill(body=Path(files[name]).read_bytes(), content_type=mime)
    else:
        route.abort()


recipes = []
if library := os.environ.get("BS_NAV_RECIPE_LIB"):
    build = c.CDLL(library).bs_nav_recipe
    build.argtypes = [c.c_uint32, c.POINTER(c.c_uint8), c.c_size_t]
    build.restype = c.c_uint32
    buf = (c.c_uint8 * 512)()
    for blocked in (0, 1, 2):
        size = build(blocked, buf, len(buf))
        assert size == (232, 256, 376)[blocked]
        recipes.append(buf[:size])

with sync_playwright() as runner:
    browser = runner.chromium.launch(executable_path=shutil.which("chromium"))
    page = browser.new_page()
    page.route("**/*", serve)
    page.goto("https://nav.test/")
    print(browser.version, page.evaluate("async r => (await import('./proof.mjs')).test(r)", recipes))
    browser.close()
