"""Feed one native BSN1 recipe to both isolated builds."""
import ctypes as c
import delivery
import os
from pathlib import Path
import sys
import subprocess
from time import perf_counter
from struct import pack
from zlib import crc32


def author():
    # The final two files exercise an older revision and an incompatible floor.
    manifest = []
    for i, (cell, revision, y) in enumerate([(0, 7, 0), (1, 7, 0), (2, 7, 0),
                                            (0, 6, 0), (0, 7, .25)]):
        x = cell*4
        data = (pack("<4sII", b"BSC1", revision, cell+1)
                + pack("<4s4I3f4I", b"BSN2", 12, 6, 0, 0, .25, .125, 45, 16, 4, 1, 1)
                + pack("<12f", x,y,0, x,y,4, x+4,y,4, x+4,y,0)
                + pack("<8I", 0,1,2,0,2,3,65536,65536))
        Path(f"{i}.bsc").write_bytes(data)
        manifest.append(crc32(data))
    return manifest


def native(manifest):
    app = c.CDLL("./regions.so")
    app.blood_thread_leave.restype = None
    assert app.blood_thread_enter() == 0
    try:
        return session(app, manifest)
    finally:
        app.blood_thread_leave()
        if delivery.MEMORY:
            print("after leave", delivery.linux_memory())
            print("after trim attempt", delivery.linux_memory(trim=True))


def session(app, manifest):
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
    original = list(trace), (ready-start)*1000, (end-ready)*1000
    arrivals = {i: Path(f"{i}.bsc").read_bytes() for i in [2, 1, 0, 4, 3]}
    payload = b"".join(arrivals[i] for i in range(5))
    crcs = (c.c_uint32 * 5)(*manifest)
    app.region_chunks.argtypes = app.floor_recipe.argtypes * 3
    app.region_chunks.restype = c.c_uint32
    assert not app.region_chunks(crcs, 5, payload, len(payload)-1, trace, 64)
    start = perf_counter()
    key = app.region_chunks(crcs, 5, payload, len(payload), trace, 64)
    ready = perf_counter()
    assert key and app.region_steps(key)
    end = perf_counter()
    assert app.region_close(key) and not app.region_steps(key)

    def run(_):
        return [delivery.native(app, buf, n, crcs, keep) for keep in (0, 1)]

    if delivery.MEMORY:
        # Separate processes keep instrumentation out of the RSS baseline.
        # Limit the glibc override to the comparison child.
        for name, binary, env in [
            ("inherited allocator", "./control", None),
            ("no tcache", "./control", {**os.environ, "GLIBC_TUNABLES": "glibc.malloc.tcache_count=0"}),
            ("LeakSanitizer", "./leak", None),
        ]:
            print(name, flush=True)
            subprocess.run([binary], input=bytes(crcs)+payload, env=env, check=True)
            print(name, "128 sessions passed", flush=True)
    scheduled = delivery.repeated(run, delivery.linux_memory)
    return list(buf[:n]), original, (list(trace), (ready-start)*1000, (end-ready)*1000), scheduled


def browser(recipe, manifest):
    from playwright.sync_api import sync_playwright
    dist = "node_modules/@recast-navigation"
    files = {
        "core": f"{dist}/core/dist/index.mjs",
        "generators": f"{dist}/generators/dist/index.mjs",
        "wasm": f"{dist}/wasm/dist/recast-navigation.wasm-compat.js",
    }
    names = ["host.mjs", "recipe.mjs", "recipe-generator.mjs", "regions.mjs",
             "solver.wasm", "regions.wasm"]
    names.extend(f"{i}.bsc" for i in range(5))
    files.update({name: name for name in names})
    html = """<script type="importmap">{"imports":{
      "recast-navigation":"/core","@recast-navigation/core":"/core",
      "@recast-navigation/generators":"/generators","@recast-navigation/wasm":"/wasm"
    }}</script>"""

    pending = {}

    def serve(route):
        key = route.request.url.removeprefix("https://regions.test/")
        if "?hold=" in key:
            file, ticket = key.split("?hold=")
            assert file in ("1.bsc", "2.bsc") and int(ticket) not in pending
            pending[int(ticket)] = route, Path(file)
        elif not key:
            route.fulfill(body=html, content_type="text/html")
        elif key in files:
            mime = "application/wasm" if key.endswith(".wasm") else "text/javascript"
            if key.endswith(".bsc"):
                mime = "application/octet-stream"
            route.fulfill(body=Path(files[key]).read_bytes(), content_type=mime)
        else:
            route.abort()

    with sync_playwright() as pw:
        host = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = host.new_page()
        page.route("**/*", serve)
        page.goto("https://regions.test/")
        runs = page.evaluate("async b => (await import('./regions.mjs')).run(...b)", [recipe, manifest])
        return runs[0], runs[1], delivery.browser(page, pending)


def report(label, trace, cycle, steps):
    assert len(trace) == 64 and trace[0] > .99 and all(.15 < v <= 1 for v in trace)
    assert abs(trace[-1] - .25) < .003
    print(label, "64 revisions including probes and steps (ms)", round(cycle, 3),
          "240 subsequent steps (ms)", round(steps, 3), "final y", trace[-1])


manifest = author()
recipe, result, chunks, scheduled = native(manifest)
report("native", *result)
report("native chunks", *chunks)
assert result[0] == chunks[0]
if "--web" in sys.argv:
    web, web_chunks, web_scheduled = browser(recipe, manifest)
    report("Chromium", *web)
    report("Chromium chunks", *web_chunks)
    assert result[0] == web[0] == web_chunks[0]
    assert scheduled == web_scheduled
    print("Matched asynchronous ticks per host", delivery.PAIRS*sum(map(len, scheduled)))
    print("64 matching heights, 192 original and 512 chunk rejections per host")
