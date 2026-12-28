"""Profile the built Blood consumer separately from the animated demo."""
import functools
import http.server
import os
from pathlib import Path
import threading

from playwright.sync_api import sync_playwright


class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        super().end_headers()

    def do_GET(self):
        if self.path == "/profile":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<!doctype html><title>Physics profile</title>")
        else:
            super().do_GET()


PROFILE = """async () => {
    if (!crossOriginIsolated) throw Error("high resolution clock unavailable");
    async function load(name, env = {}) {
        const data = await (await fetch(name + ".wasm")).arrayBuffer();
        const {instance} = await WebAssembly.instantiate(data, {env});
        instance.exports.__wasm_call_ctors?.();
        return instance.exports;
    }
    const rows = [];
    for (const count of [50, 500, 4096, 97, 128]) {
        const times = [];
        const solver = await load("solver");
        const app = await load("profile", {...solver, profile_mark(phase) {
            const t = performance.now();
            if (phase !== times.length % 3) throw Error("invalid marker");
            times.push(t);
        }});
        if (app.profile_scene(count) !== 70 || times.length !== 210)
            throw Error("incomplete profile");
        const samples = [];
        for (let i = 30; i < times.length; i += 3)
            samples.push(times[i+2] - times[i+1]);
        samples.sort((a,b) => a-b);
        rows.push([count, samples[29], samples[56]]);
    }
    return rows;
}"""

web = Path(__file__).resolve().parents[2] / "backends/physics-rapier/target/web"
handler = functools.partial(Handler, directory=str(web))
with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{server.server_port}/profile")
            print("Chromium", browser.version)
            for n, median, p95 in page.evaluate(PROFILE):
                print(f"{n} {'controllers' if n == 128 else 'bodies'}: frame ms p50={median:.3f} p95={p95:.3f}")
            browser.close()
    finally:
        server.shutdown()
