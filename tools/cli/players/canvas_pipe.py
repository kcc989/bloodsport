"""Bounded terrain canvas capture. Only four fixed assets are available to the page."""
import asyncio
from base64 import b64decode
import hashlib
import json
import os
import sys
from pathlib import Path
from time import monotonic_ns

from playwright.async_api import async_playwright

from measure import WEB, command, decode, observation, provenance
from transport import fingerprint, publish

ORIGIN = "http://terrain.invalid/"
ASSETS = {ORIGIN + name: WEB / name for name in ("sandbox.html", "terrain.bpsc", "drop.wasm", "solver.wasm")}
SCHEMA = "terrain.contacts.v2"

# Dedicated worker receives only an ImageBitmap snapshot. Each in-flight
# request owns one bitmap and encoding target, bounded by the host semaphore.
WORKER = """() => {
    const source = `
        onmessage = async ({data: {index, bitmap}}) => {
            try {
                const target = new OffscreenCanvas(bitmap.width, bitmap.height);
                target.getContext("bitmaprenderer").transferFromImageBitmap(bitmap);
                const blob = await target.convertToBlob({type:"image/png"});
                if (!blob || blob.size > 8388608) throw Error("invalid canvas PNG");
                const start = performance.now();
                const png = new FileReaderSync().readAsDataURL(blob).split(",")[1];
                postMessage({index, png, conversion: performance.now()-start});
            } catch (e) {
                postMessage({index, error: String(e)});
            } finally { bitmap.close(); }
        };
    `;
    const url = URL.createObjectURL(new Blob([source], {type:"text/javascript"}));
    const worker = new Worker(url);
    URL.revokeObjectURL(url);
    const jobs = new Map();
    worker.onmessage = ({data}) => {
        const job = jobs.get(data.index);
        jobs.delete(data.index);
        if (data.error) job.reject(Error(data.error));
        else job.resolve(data);
    };
    worker.onerror = () => {
        for (const job of jobs.values()) job.reject(Error("canvas worker failed"));
        jobs.clear();
    };
    window.encodeCanvas = async (index, canvas) => {
        const bitmap = await createImageBitmap(canvas);
        return new Promise((resolve, reject) => {
            jobs.set(index, {resolve, reject});
            worker.postMessage({index, bitmap}, [bitmap]);
        });
    };
}"""

# Each Step handler and observation runs synchronously up to the first await.
# toBlob snapshots the bitmap at invocation. New input can proceed during PNG encoding.
CAPTURE = """async ([index, body, surface, steps, push]) => {
    const begin = performance.now();
    if ((window.captureIndex ?? -1) !== index) throw Error("out of order input");
    window.captureIndex = index + 1;
    if (push) {
        document.querySelector("#value").value = "0.15";
        document.querySelector("#apply").click();
        if (!document.querySelector("#status").textContent.startsWith("Applied"))
            throw Error("impulse rejected");
    }
    const button = document.querySelector("#step");
    for (let i=0; i<steps; ++i) button.click();
    const frame = Number(document.querySelector("#stats").textContent.split(" ")[1]);
    const values = window.terrainRead([body, surface]);
    const canvas = document.querySelector("canvas");
    const stepped = performance.now();
    // Depth two favors latency. Retain one immediate PNG while the next input arrives.
    if (window.immediatePNG) {
        const png = canvas.toDataURL("image/png").split(",")[1];
        if (!png || png.length > 11184812) throw Error("invalid canvas PNG");
        return [frame, values, png, [stepped-begin, performance.now()-stepped, 0]];
    }
    if (window.encodeCanvas) {
        const {png, conversion} = await window.encodeCanvas(index, canvas);
        return [frame, values, png, [stepped-begin,Math.max(0, performance.now()-stepped-conversion),conversion]];
    }
    let encoded;
    const png = await new Promise((resolve, reject) => {
        canvas.toBlob(blob => {
            if (!blob || blob.size > 8388608) return reject(Error("invalid canvas PNG"));
            encoded = performance.now();
            const reader = new FileReader();
            reader.onload = () => resolve(reader.result.split(",")[1]);
            reader.onerror = () => reject(Error("canvas read failed"));
            reader.readAsDataURL(blob);
        }, "image/png");
    });
    return [frame, values, png, [stepped-begin,encoded-stepped,performance.now()-encoded]];
}"""


async def serve(route):
    path = ASSETS.get(route.request.url)
    if path and not path.is_symlink() and route.request.method == "GET":
        await route.fulfill(path=path)
    else:
        await route.abort()


async def capture(page, index, text):
    action = json.loads(text)
    body, surface, steps = decode(command(action))
    start = monotonic_ns()
    frame, values, png, phases = await page.evaluate("arg => window.captureTerrain(arg)",
                                             [index, body, surface, steps, action.startswith("push-")])
    raw = b64decode(png, validate=True)
    if not 0 < len(raw) <= 8388608:
        raise ValueError("invalid PNG length")
    return observation(frame, values[0], values[1:], True), raw, start, phases


async def pump(page, depth, metadata):
    folder = Path(os.environ["BLOODSPORT_PLAY_FRAMES"])
    waiting = asyncio.Queue(depth)
    free = asyncio.Semaphore(depth)

    reader = asyncio.StreamReader()
    pipe, _ = await asyncio.get_running_loop().connect_read_pipe(
        lambda: asyncio.StreamReaderProtocol(reader), sys.stdin.buffer)

    async def submit():
        try:
            for index in range(65):
                line = await reader.readline()
                if not line:
                    return
                if index == 64:
                    raise ValueError("capture input limit exceeded")
                text = line.decode().strip()
                await free.acquire()
                task = asyncio.create_task(capture(page, index, text))
                await waiting.put((index, text, task))
        finally:
            await waiting.put(None)

    previous = fingerprint(SCHEMA)
    print(json.dumps(previous), flush=True)
    samples = []
    producer = asyncio.create_task(submit())
    try:
        while True:
            entry = await waiting.get()
            if entry is None:
                await producer
                break
            index, text, task = entry
            values, png, start, phases = await task
            (folder / f"{index:04d}.png").write_bytes(png)
            samples.append(dict(tick=index, sim_frame=values["sim.frame"],
                                action_ms=phases[0], canvas_encode_ms=phases[1],
                                blob_conversion_ms=phases[2], through_write_ns=monotonic_ns()-start,
                                png_bytes=len(png), png_sha256=hashlib.sha256(png).hexdigest()))
            previous = publish(SCHEMA, index, previous, text, values, metadata)
            free.release()
    finally:
        pipe.close()
        producer.cancel()
    (folder / "profile.json").write_text(json.dumps(dict(format="bloodsport.canvas-pipeline.1",
        scope="action through ordered PNG write", depth=depth, readback=metadata["readback"], samples=samples)) + "\n")


async def run(depth):
    if not 2 <= depth <= 4:
        raise ValueError("expected pipeline depth 2..4")
    async with async_playwright() as engine:
        browser = await engine.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
            env={k:v for k,v in os.environ.items() if k not in ("DISPLAY", "XAUTHORITY")},
            args=["--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
                  "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        try:
            page = await browser.new_page(service_workers="block", viewport={"width":1240, "height":920})
            await page.route("**/*", serve)
            await page.goto(ORIGIN + "sandbox.html")
            await page.wait_for_function("typeof window.terrainRead === 'function'")
            # Prime PNG encoding and transfer with the initial state, without any input or step.
            await page.evaluate("() => { window.captureTerrain = " + CAPTURE + " }")
            await page.evaluate("enabled => { window.immediatePNG = enabled }", depth == 2)
            if depth == 4:
                await page.evaluate(WORKER)
            initial = await asyncio.wait_for(page.evaluate("() => window.captureTerrain([-1,2,0,0,false])"), 15)
            if initial[0] != 0:
                raise ValueError("warm-up advanced simulation")
            metadata = dict(provenance(browser.version), renderer="Chromium sandbox canvas",
                            pipeline=depth, readback={2:"toDataURL",3:"toBlob",4:"worker"}[depth],
                            driver_request="SwiftShader", source="terrain canvas")
            metadata["sha256"].pop("browser.py")
            metadata["sha256"]["canvas_pipe.py"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
            await pump(page, depth, metadata)
        finally:
            await browser.close()
