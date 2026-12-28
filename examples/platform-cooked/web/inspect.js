import {startSelected, readSelected} from "./host.js";

import {preview} from "./preview.js";

const field = document.querySelector("#files");
const pin = document.querySelector("#pin");
const load = document.querySelector("#load");
const cancel = document.querySelector("#cancel");
const progress = document.querySelector("progress");
const status = document.querySelector("output");
const errors = new Map([[-1,"Read failed"],[-2,"Invalid manifest or budget exceeded"],
  [-3,"Incomplete file"],[-8,"Cancelled"],[-9,"File exceeds declared size"],
  [-10,"Content mismatch"],[-11,"Invalid cooked data"],[-12,"Exceeds preview limits"],
  [-13,"Source changed"],[-15,"Stale request"]]);

// A fresh instance per inspection keeps suspended calls isolated. No WASM
// memory view, catalog reference or OS path crosses an asynchronous boundary.
async function inspect(module, manifest, pair, signal, renderer, expected) {
  if (expected && !/^[0-9a-f]{64}$/.test(expected)) return "Invalid manifest digest";
  const meta = await readSelected(manifest, 4096, signal);
  if (signal.aborted) return "Cancelled";
  if (meta.status <= 0) return "Invalid manifest";
  const requests = [];
  let app;
  function abort() {
    for (const stream of requests) stream?.cancel();
  }
  async function pull(slot, limit, ptr, capacity) {
    if (signal.aborted) return -8n;
    if (slot !== 0 && slot !== 1) return -1n;
    // Yield between pulls so the last verified clip keeps drawing.
    if (renderer) await new Promise(resolve => requestAnimationFrame(() => resolve()));
    if (signal.aborted) return -8n;
    const request = requests[slot] ??= startSelected(pair[slot], Number(limit));
    const {status, bytes} = await request.next();
    if (signal.aborted) return -8n;
    if (status > 0) {
      if (status > Number(capacity)) return -1n;
      new Uint8Array(app.memory.buffer, ptr >>> 0, status).set(bytes);
      progress.value += status;
    }
    return BigInt(status);
  }
  const instance = await WebAssembly.instantiate(module, {
    env:{bs_local_pull:new WebAssembly.Suspending(pull)}
  });
  if (signal.aborted) return "Cancelled";
  app = instance.exports;
  app.__wasm_call_ctors?.();
  const lanes = 196608, maxVertices = 65536, maxMatrices = 32768;
  const header = 32 + (renderer ? (maxVertices+maxMatrices)*64 + lanes*8 : 0);
  let transferred = false;
  const size = meta.status + header + (expected ? 64 : 0);
  const ptr = app.blood_alloc(size, 16) >>> 0;
  if (!ptr) return "Allocation failed";
  signal.addEventListener("abort", abort, {once:true});
  try {
    const bind = ptr+32, poses = bind+maxVertices*64;
    const xyz = poses+maxMatrices*64, indices = xyz+lanes*4;
    new Uint8Array(app.memory.buffer, ptr + header, meta.status).set(meta.bytes);
    if (expected) {
      const offset = ptr + header + meta.status;
      new Uint8Array(app.memory.buffer,offset,64).set(new TextEncoder().encode(expected));
      if (app.bs_local_pin(ptr+header,meta.status,offset,64) !== 1) return "Manifest mismatch";
    }
    const args = [ptr+header,meta.status,ptr,5];
    const result = renderer ?
      await WebAssembly.promising(app.bs_local_preview)(...args,bind,maxVertices,poses,maxMatrices,indices,lanes) :
      await WebAssembly.promising(app.bs_local_load)(...args);
    if (signal.aborted) return "Cancelled";
    if (result !== 1) return errors.get(result) ?? "Load failed";
    const memory = app.memory.buffer;
    const [vertices,joints,tracks,count,ticks] = new Uint32Array(memory,ptr,5);
    if (renderer?.active) {
      renderer.publish({
        ticks,
        sample(tick) {
          if (tick < 0 || tick >= ticks || !app.bs_local_deform(bind,vertices,
              poses+tick*joints*64,joints,xyz,vertices*3)) throw Error("Skinning failed");
          return new Float32Array(app.memory.buffer,xyz,vertices*3);
        },
        close() { app.blood_free(ptr,size); }
      },new Uint32Array(memory,indices,count));
      transferred = true;
    }
    return vertices + " vertices · " + joints + " joints · " + tracks + " tracks";
  } finally {
    signal.removeEventListener("abort", abort);
    for (const stream of requests) stream?.close();
    if (!transferred) app.blood_free(ptr, size);
  }
}

async function setup() {
  if (!WebAssembly.Suspending || !WebAssembly.promising) {
    field.disabled = pin.disabled = true;
    status.textContent = "This example needs WebAssembly JS Promise Integration.";
    return;
  }
  // Only executable code is served. The selected files never enter the web root.
  const module = await WebAssembly.compileStreaming(fetch("./reader.wasm"));
  const renderer = await preview(module).catch(() => null);
  if (!renderer) document.querySelector("#preview").textContent = "WebGPU unavailable · Metadata only";
  let active, files;
  field.onchange = () => {
    active?.abort();
    active = null;
    cancel.disabled = true;
    pin.disabled = false;
    progress.value = 0;
    files = ["manifest.json","mesh.bmas","clip.bmas"].map(name =>
      Array.from(field.files).find(f => f.name === name));
    load.disabled = field.files.length !== 3 || !files.every(Boolean);
    load.textContent = "Load";
    status.textContent = load.disabled ? "Select all three cooked files" : "Ready";
  };
  cancel.onclick = () => active?.abort();
  load.onclick = async () => {
    const request = active = new AbortController();
    load.disabled = pin.disabled = true;
    cancel.disabled = false;
    progress.max = files[1].size + files[2].size || 1;
    progress.value = 0;
    status.textContent = "Reading…";
    let message;
    try { message = await inspect(module, files[0], files.slice(1), request.signal, renderer?.active ? renderer : null, pin.value); }
    catch (error) { console.error(error); message = "Load failed"; }
    if (active !== request) return;
    active = null;
    cancel.disabled = true;
    status.textContent = message;
    load.textContent = "Restart";
    load.disabled = pin.disabled = false;
  };
  addEventListener("pagehide", () => active?.abort());
  if (field.files.length) field.onchange();
}
setup().catch(error => { console.error(error); status.textContent = "Module unavailable"; });
