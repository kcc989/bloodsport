"""Replay a shared timestamped input trace through Chromium WASM and native Blood."""
import ctypes as c
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright

out = Path(__file__).resolve().parents[2] / "target/interactive-platform"
# Ordered down/repeat/up within tick 60, held key interrupted by blur, second jump.
trace = {60: [[1, 44], [1, 44], [2, 44]], 85: [[1, 44], [4, 0]],
         172: [[1, 44]], 173: [[2, 44]]}
frames = [[tick * 1_000_000_000 // 60, trace.get(tick, [])] for tick in range(300)]


def native():
    scene = c.CDLL(str(out / "native/libscene.so"))
    u32, size = c.c_uint32, c.c_size_t
    ids = (u32 * 2)()
    record = (u32 * 16)()
    scene.launch_key.argtypes = [u32, c.c_int32, c.c_int32, c.c_uint64]
    scene.launch_frame.argtypes = [c.POINTER(u32), size, c.POINTER(u32), size,
                                    u32, u32, u32, u32]
    scene.launch_open.argtypes = scene.launch_close.argtypes = [c.POINTER(u32), size]
    assert scene.launch_version() == 65536 and scene.launch_open(ids, 2) == 1
    held, result = 0, []
    try:
        for stamp, events in frames:
            jump = 0
            for kind, code in events:
                bits = scene.launch_key(held, kind, code, stamp)
                held = bits & 1
                jump |= bits >> 1
            assert scene.launch_frame(ids, 2, record, 1, 640, 400, 1, jump) == 1
            result.append([held, jump, *record])
    finally:
        assert scene.launch_close(ids, 2) == 1
    return result


def chromium(port):
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        page = browser.new_page()
        page.goto(f"http://127.0.0.1:{port}/host.js")
        result = page.evaluate("""async frames => {
            async function load(url, imports = {}) {
                const {instance} = await WebAssembly.instantiateStreaming(fetch(url), imports);
                instance.exports.__wasm_call_ctors?.();
                return instance.exports;
            }
            const app = await load("scene.wasm", {env:await load("solver.wasm")});
            if (app.launch_version() !== 65536) throw Error("Version");
            const ptr = app.blood_alloc(80, 16);
            if (!ptr) throw Error("Allocation");
            new Uint32Array(app.memory.buffer, ptr, 2).fill(0);
            if (app.launch_open(ptr, 2) !== 1) throw Error("Open");
            const result = [];
            let held = 0;
            for (const [stamp, events] of frames) {
                let jump = 0;
                for (const [kind, code] of events) {
                    const bits = app.launch_key(held, kind, code, BigInt(stamp));
                    held = bits & 1;
                    jump |= bits >> 1;
                }
                if (app.launch_frame(ptr, 2, ptr + 16, 1, 640, 400, 1, jump) !== 1)
                    throw Error("Frame");
                result.push([held, jump, ...new Uint32Array(app.memory.buffer, ptr + 16, 16)]);
            }
            if (app.launch_close(ptr, 2) !== 1) throw Error("Close");
            app.blood_free(ptr, 80);
            return result;
        }""", frames)
        browser.close()
        return result


expected = native()
assert expected[60][:2] == [0, 1] and expected[85][:2] == [0, 1]
assert expected[172][:2] == [1, 1] and expected[173][:2] == [0, 0]
handler = partial(SimpleHTTPRequestHandler, directory=str(out / "web"))
with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        actual = chromium(server.server_port)
    finally:
        server.shutdown()
for i, (left, right) in enumerate(zip(expected, actual, strict=True)):
    assert left == right, (i, left, right)
print(f"{len(actual)} matching key states, edges and 64-byte triangle records")
