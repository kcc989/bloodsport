"""Feed one native BSN1 recipe to both isolated builds."""
import ctypes as c
import os
from pathlib import Path
import sys
from time import perf_counter


def native():
    app = c.CDLL("./regions.so")
    app.floor_recipe.argtypes = [c.c_void_p, c.c_size_t]
    app.region_run.argtypes = app.floor_recipe.argtypes * 2
    app.region_run.restype = c.c_uint32
    for f in (app.region_steps, app.region_close):
        f.argtypes = [c.c_uint32]
        f.restype = c.c_bool
    buf = (c.c_uint8 * 512)()
    n = app.floor_recipe(buf, len(buf))
    assert 0 < n <= len(buf)
    trace = (c.c_float * 64)()
    start = perf_counter()
    key = app.region_run(buf, n, trace, len(trace))
    ready = perf_counter()
    assert key and app.region_steps(key)
    end = perf_counter()
    assert app.region_close(key) and not app.region_steps(key)
    return list(buf[:n]), (list(trace), (ready-start)*1000, (end-ready)*1000)


def browser(recipe):
    from playwright.sync_api import sync_playwright
    dist = "node_modules/@recast-navigation"
    files = {
        "core": f"{dist}/core/dist/index.mjs",
        "generators": f"{dist}/generators/dist/index.mjs",
        "wasm": f"{dist}/wasm/dist/recast-navigation.wasm-compat.js",
    }
    names = ["host.mjs", "recipe.mjs", "recipe-generator.mjs", "regions.mjs",
             "solver.wasm", "regions.wasm"]
    files.update({name: name for name in names})
    html = """<script type="importmap">{"imports":{
      "recast-navigation":"/core","@recast-navigation/core":"/core",
      "@recast-navigation/generators":"/generators","@recast-navigation/wasm":"/wasm"
    }}</script>"""

    def serve(route):
        key = route.request.url.removeprefix("https://regions.test/")
        if not key:
            route.fulfill(body=html, content_type="text/html")
        elif key in files:
            mime = "application/wasm" if key.endswith(".wasm") else "text/javascript"
            route.fulfill(body=Path(files[key]).read_bytes(), content_type=mime)
        else:
            route.abort()

    with sync_playwright() as pw:
        host = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = host.new_page()
        page.route("**/*", serve)
        page.goto("https://regions.test/")
        return page.evaluate("async b => (await import('./regions.mjs')).run(b)", recipe)


def report(label, trace, cycle, steps):
    assert len(trace) == 64 and trace[0] > .99 and all(.15 < v <= 1 for v in trace)
    assert abs(trace[-1] - .25) < .003
    print(label, "64 revisions including probes and steps (ms)", round(cycle, 3),
          "240 subsequent steps (ms)", round(steps, 3), "final y", trace[-1])


recipe, result = native()
report("native", *result)
if "--web" in sys.argv:
    web = browser(recipe)
    report("Chromium", *web)
    assert result[0] == web[0]
    print("64 matching heights, 192 rejected updates per host")
