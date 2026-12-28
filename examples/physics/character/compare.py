"""Compare the optional consumer in native Blood and Chromium WASM."""
import ctypes
import functools
import http.server
import os
from pathlib import Path
import threading

from playwright.sync_api import sync_playwright

lib = ctypes.CDLL(str(Path("motion.so").resolve()))
lib.root_trace.restype = ctypes.c_float
native = lib.root_trace()
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory="web")
with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            web = page.evaluate("""async () => {
                async function load(path, env = {}) {
                    const bytes = await (await fetch(path)).arrayBuffer();
                    const {instance} = await WebAssembly.instantiate(bytes, {env});
                    instance.exports.__wasm_call_ctors?.();
                    return instance.exports;
                }
                const app = await load('motion.wasm', await load('solver.wasm'));
                return app.root_trace();
            }""")
            browser.close()
    finally:
        server.shutdown()
print(f"3 m animation, collision-limited travel {native:.7f} native, {web:.7f} browser")
assert 1.62 < native < 1.66 and abs(native-web) < .0001
