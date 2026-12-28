"""Run the native stream consumer, then draw its decoded output on loopback."""
from pathlib import Path
import os
import subprocess
from statistics import median

trials = int(os.environ.get("STREAM_TRIALS","0"))
if not 0 <= trials <= 100:
    raise ValueError("STREAM_TRIALS must be between 0 and 100")

mesh = Path("mesh.bmas").read_bytes()
Path("truncated").write_bytes(mesh[:-1])
Path("oversize").write_bytes(mesh+b"x")
Path("damaged").write_bytes(mesh[:-1]+bytes([mesh[-1]^1]))
for _ in range(max(1,trials)):
    subprocess.run(["../sample"],input=b"raw",check=True)

import asyncio
import jobs
asyncio.run(jobs.check(Path.cwd(),trials))

from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from threading import Thread
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

Path("index.html").write_text('<input type=file multiple hidden><canvas></canvas>')
with ThreadingHTTPServer(("127.0.0.1", 0), SimpleHTTPRequestHandler) as http, sync_playwright() as p:
    Thread(target=http.serve_forever, daemon=True).start()
    browser = p.chromium.launch(executable_path="/usr/bin/chromium", args=[
        "--enable-unsafe-webgpu", "--enable-features=Vulkan",
        "--use-vulkan=swiftshader", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
    ])
    modes = ("raw","zlib","worker","warm")
    samples = {mode:[] for mode in modes}
    reference = None
    for i in range(trials+1):
        start = i % len(modes) if i < trials else 0
        for mode in modes[start:] + modes[:start]:
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{http.server_port}/")
            suffix = "" if mode == "raw" else ".zlib"
            page.locator("input").set_input_files(["manifest.json","mesh.bmas"+suffix,
                "clip.bmas"+suffix,"material.json","texture.bmas"])
            result = page.evaluate("""async ([verify,mode]) => (await import('./draw.js')).prepare(
                document.querySelector('input').files,document.querySelector('canvas'),verify,mode)""",
                [i == trials,mode])
            if i < trials:
                print(mode,result["metrics"])
                samples[mode].append(result["metrics"])
            else:
                del result["metrics"]
                print(browser.version,mode,result)
                shots = []
                for pose in (0,1,0):
                    page.evaluate("i => draw(i)",pose)
                    shot = Image.open(BytesIO(page.locator("canvas").screenshot())).convert("RGB")
                    assert sum(g > 100 and g > 1.5*r for r,g,b in shot.get_flattened_data()) > 5000
                    shots.append(shot)
                changed = sum(max(rgb)>20 for rgb in ImageChops.difference(*shots[:2]).get_flattened_data())
                assert changed > 20000 and ImageChops.difference(shots[0],shots[2]).getbbox() is None
                if reference is None:
                    reference = shots
                assert all(ImageChops.difference(a,b).getbbox() is None for a,b in zip(reference,shots))
                print(mode,"changed pixels",changed,"exact replay")
                if mode == "worker":
                    sizes = page.evaluate("""async () => {
                      const {decodeQueue} = await import("./queue.js");
                      const module = await WebAssembly.compileStreaming(fetch("scene.wasm"));
                      const jobs = decodeQueue(module);
                      const files = Array.from(document.querySelector("input").files);
                      const abort = async job => {
                        try { await job.result; } catch (e) {
                          if (e.name === "AbortError") return;
                          throw e;
                        }
                        throw Error("published cancelled work");
                      };
                      const a = jobs.load(files);
                      const first = abort(a);
                      const b = jobs.load(files,() => b.cancel());
                      await Promise.all([first,abort(b)]);
                      const broken = files.slice();
                      broken[2] = new File([files[2].slice(0,-1)],"short");
                      const rejected = await jobs.load(broken).result.then(() => false,() => true);
                      if (!rejected) throw Error("accepted truncated clip");
                      const replacement = jobs.load(files);
                      b.cancel();
                      const {buffers} = await replacement.result;
                      if (buffers[0].byteLength !== 10280*64) throw Error("replacement failed");
                      const firstBytes = new Uint8Array(buffers[0]);
                      const sizes = [];
                      for (let i=2;i<=13;i++) {
                        const next = await jobs.load(files).result;
                        const bytes = new Uint8Array(next.buffers[0]);
                        if (next.run !== i || !bytes.every((x,k) => firstBytes[k] === x))
                          throw Error("warm mismatch");
                        sizes.push(next.wasmBytes);
                      }
                      if (Math.max(...sizes) > 8388608) throw Error("retained memory");
                      const last = jobs.load(files);
                      const pending = abort(last);
                      jobs.close();
                      await pending;
                      for (const limits of [{maxJobs:1},{retainBytes:1}]) {
                        const limited = decodeQueue(module,limits);
                        for (let i=0;i<2;i++)
                          if ((await limited.load(files).result).run !== 1) throw Error("retirement failed");
                        limited.close();
                      }
                      try { jobs.load(files); } catch { return sizes; }
                      throw Error("accepted load after close");
                    }""")
                    print("warm linear bytes",sizes)
            page.evaluate("release()")
            page.close()
    for mode,rows in samples.items():
        if rows:
            print(mode,"median", {k:median(x[k] for x in rows) for k in rows[0]})
    browser.close()
    http.shutdown()
