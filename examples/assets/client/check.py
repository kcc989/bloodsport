"""Loopback fetch of cooked BMAS records into a WASM SDK consumer."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright

with ThreadingHTTPServer(("127.0.0.1", 0), SimpleHTTPRequestHandler) as http, sync_playwright() as p:
    Thread(target=http.serve_forever, daemon=True).start()
    browser = p.chromium.launch(executable_path="/usr/bin/chromium")
    page = browser.new_page()
    page.goto(f"http://127.0.0.1:{http.server_port}/")
    data = page.evaluate("""async () => {
      const {instance} = await WebAssembly.instantiateStreaming(fetch("reader.wasm"));
      const app = instance.exports;
      app.__wasm_call_ctors?.();
      const buffers = [];
      const read = async path => {
        const response = await fetch(path);
        if (response.status === 404) return [0,0];
        if (!response.ok) throw Error(response.statusText);
        const bytes = new Uint8Array(await response.arrayBuffer());
        const ptr = app.blood_alloc(bytes.length,16) >>> 0;
        if (!ptr) throw Error("allocation failed");
        new Uint8Array(app.memory.buffer,ptr,bytes.length).set(bytes);
        buffers.push([ptr,bytes.length]);
        return [ptr,bytes.length];
      };
      const [manifest,mesh,clip,missing] = await Promise.all(
        ["manifest.json","mesh.bmas","clip.bmas","missing.bmas"].map(read));
      const out = app.blood_alloc(16,16) >>> 0;
      if (!out) throw Error("allocation failed");
      const run = arg => app.sample_cooked(...manifest,...mesh,...arg,out,4);
      const absent = run(missing);
      const loaded = run(clip);
      const poses = Array.from(new Float32Array(app.memory.buffer,out,4));
      const zMesh = await read("mesh.bmas.zlib"), zClip = await read("clip.bmas.zlib");
      const compressed = () => app.sample_zlib(...manifest,...zMesh,...zClip,out,4);
      new Float32Array(app.memory.buffer,out,4).fill(0);
      if (compressed() !== 1 || !new Float32Array(app.memory.buffer,out,4).every((x,i) => poses[i] === x))
        throw Error("compressed pose mismatch");
      new Uint8Array(app.memory.buffer)[zMesh[0]+zMesh[1]-1] ^= 1;
      if (compressed() !== 0) throw Error("corrupt zlib checksum accepted");
      new Uint8Array(app.memory.buffer)[clip[0]+100] ^= 1;
      const corrupt = run(clip);
      for (const [ptr,size] of [...buffers,[out,16]]) app.blood_free(ptr,size);
      return {absent,loaded,poses,corrupt};
    }""")
    assert [data[k] for k in ("absent", "loaded", "corrupt")] == [2, 1, 3], data
    native = json.loads(Path("native.json").read_text())
    error = max(abs(a-b) for a,b in zip(native, data["poses"], strict=True))
    assert error < 1e-5, data
    print(browser.version, data, "max native difference", error)
    browser.close()
    http.shutdown()
