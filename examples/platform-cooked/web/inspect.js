import {startSelectedAt, readSelected} from "./host.js";

import {preview} from "./preview.js";

const folder = document.querySelector("#folder");
const source = document.querySelector("#source");
const names = ["manifest.json","mesh.bmas","clip.bmas"];
const hold = document.querySelector("#hold");
const burst = document.querySelector("#burst");
const metrics = document.querySelector("#timing");
const field = document.querySelector("#files");
const reuse = document.querySelector("#reuse");
const cached = document.querySelector("#cached");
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
async function inspect(module, manifest, pair, signal, renderer, expected, cache, ticket, reopen, timing) {
  if (expected && !/^[0-9a-f]{64}$/.test(expected)) return "Invalid manifest digest";
  const meta = await readSelected(manifest, 4096, signal);
  if (signal.aborted) return "Cancelled";
  if (meta.status <= 0) return "Invalid manifest";
  const warm = timing.budget>1 && renderer?.same(meta.bytes);
  timing.reuse = !!warm;
  const requests = [];
  let transport = 0, eof;
  let app;
  function abort() {
    for (const stream of requests) stream?.cancel();
  }
  async function pull(slot, limit, ptr, capacity) {
    if (signal.aborted) return -8n;
    if (slot !== 0 && slot !== 1) return -1n;
    const start = performance.now();
    if (timing.pulls++ % timing.budget === 0 && renderer) {
      await new Promise(resolve => requestAnimationFrame(() => resolve()));
      timing.yield += performance.now()-start;
    }
    if (signal.aborted) return -8n;
    const size = Number(limit);
    const first = slot === 0 && !requests[slot];
    // The cache belongs to this selection and digest only. Re-submit it
    // through the new catalog request, then read only the suffix from File.
    const prefix = first && !warm && cache?.bytes && pair[0].size === size &&
      cache.bytes.length < size ? cache.bytes : null;
    const request = requests[slot] ??= startSelectedAt(pair[slot], size, prefix?.length ?? 0);
    const {status, bytes} = prefix ? {status:prefix.length,bytes:prefix} : await request.next();
    if (signal.aborted) return -8n;
    if (status > 0) {
      if (status > Number(capacity)) return -1n;
      new Uint8Array(app.memory.buffer, ptr >>> 0, status).set(bytes);
      if (first && cache && status < size) {
        cache.bytes = bytes;
        if (prefix) cached.textContent = "Reused " + status + " prefix bytes";
      }
      progress.value += status;
    }
    const end = performance.now();
    transport += end-start;
    if (slot === 1 && status === 0) eof=end;
    return BigInt(status);
  }
  const instance = await WebAssembly.instantiate(module, {
    env:{bs_local_pull:new WebAssembly.Suspending(pull)}
  });
  if (signal.aborted) return "Cancelled";
  app = instance.exports;
  app.__wasm_call_ctors?.();
  const lanes = 196608, maxVertices = 65536, maxMatrices = 32768;
  const header = 32 + (renderer && !warm ? (maxVertices+maxMatrices)*64 + lanes*8 : 0);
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
    const begin = performance.now();
    const result = warm ?
      await WebAssembly.promising(app.bs_local_recheck)(ptr+header,meta.status) : renderer ?
      await WebAssembly.promising(app.bs_local_preview)(...args,bind,maxVertices,poses,maxMatrices,indices,lanes) :
      await WebAssembly.promising(app.bs_local_load)(...args);
    if (signal.aborted) return "Cancelled";
    const end = performance.now();
    timing.read = Math.max(0,transport-timing.yield);
    timing.verify = Math.max(0,(eof ?? end)-begin-transport);
    timing.finish = end-(eof ?? end);
    if (result !== 1) return errors.get(result) ?? "Load failed";
    if (timing.hold) {
      const gate = await renderer.awaitFrame(signal,timing);
      if (gate !== 1) return gate === -16 ? "Expired" : "Cancelled";
    }
    const latest = await readSelected(await reopen(),4096,signal);
    if (signal.aborted) return "Cancelled";
    if (latest.status !== meta.status || !latest.bytes.every((b,i) => b === meta.bytes[i]))
      return "Source changed";
    if (warm) {
      const result = renderer.retain(ticket,meta.bytes,latest.bytes);
      return result === 0 ? "Unchanged" : errors.get(result) ?? "Load failed";
    }
    const memory = app.memory.buffer;
    const [vertices,joints,tracks,count,ticks] = new Uint32Array(memory,ptr,5);
    if (renderer) {
      const accepted = renderer.publish({
        ticks,
        sample(tick) {
          if (tick < 0 || tick >= ticks || !app.bs_local_deform(bind,vertices,
              poses+tick*joints*64,joints,xyz,vertices*3)) throw Error("Skinning failed");
          return new Float32Array(app.memory.buffer,xyz,vertices*3);
        },
        close() { app.blood_free(ptr,size); }
      },new Uint32Array(memory,indices,count),ticket,meta.bytes,latest.bytes,timing);
      if (accepted === 0) return "Unchanged";
      if (accepted !== 1) return errors.get(accepted) ?? "Load failed";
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
    field.disabled = pin.disabled = reuse.disabled = true;
    status.textContent = "This example needs WebAssembly JS Promise Integration.";
    return;
  }
  // Only executable code is served. The selected files never enter the web root.
  const module = await WebAssembly.compileStreaming(fetch("./reader.wasm"));
  const renderer = await preview(module).catch(() => null);
  hold.disabled = burst.disabled = !renderer;
  if (!renderer) document.querySelector("#preview").textContent = "WebGPU unavailable · Metadata only";
  let active, files, directory, saved = null;
  async function current(dir,name) {
    // Never prompt during a refresh. Resolve each leaf again after replacement.
    if (await dir.queryPermission({mode:"read"}) !== "granted") throw new DOMException("Access unavailable","NotAllowedError");
    return (await dir.getFileHandle(name)).getFile();
  }
  function clearCache() {
    saved = null;
    cached.textContent = "";
  }
  pin.oninput = reuse.onchange = clearCache;
  folder.disabled = typeof window.showDirectoryPicker !== "function";
  if (folder.disabled) source.textContent = "Folder refresh unavailable. Select snapshots above.";
  folder.onclick = async () => {
    let chosen;
    try { chosen = await window.showDirectoryPicker({mode:"read"}); }
    catch (error) {
      if (error.name !== "AbortError") source.textContent = "Folder unavailable";
      return;
    }
    field.value = "";
    field.onchange();
    directory = chosen;
    source.textContent = "Folder selected · Reads only the three named files";
    reuse.checked = false;
    reuse.disabled = true;
    load.disabled = false;
    load.textContent = "Poll folder";
    status.textContent = "Ready";
  };
  field.onchange = () => {
    directory = null;
    if (!folder.disabled) source.textContent = "";
    active?.abort();
    active = null;
    cancel.disabled = true;
    pin.disabled = reuse.disabled = false;
    clearCache();
    progress.value = 0;
    files = names.map(name =>
      Array.from(field.files).find(f => f.name === name));
    load.disabled = field.files.length !== 3 || !files.every(Boolean);
    load.textContent = "Load";
    status.textContent = load.disabled ? "Select all three cooked files" : "Ready";
  };
  cancel.onclick = () => active?.abort();
  load.onclick = async () => {
    if (reuse.checked && !pin.value) {
      status.textContent = "Enter a manifest digest to enable reuse";
      return;
    }
    active?.abort();
    const request = active = new AbortController();
    const dir = directory;
    const target = renderer?.active ? renderer : null;
    const timing = {start:performance.now(), hold:!!target && hold.checked, budget:target && burst.checked ? 4 : 1,
      pulls:0, reuse:false, yield:0, read:0, verify:0, finish:0, upload:0};
    const ticket = target?.begin();
    load.disabled = pin.disabled = reuse.disabled = true;
    const cache = reuse.checked && pin.value ?
      {bytes:saved?.file === files[1] && saved.pin === pin.value ? saved.bytes : null} : null;
    clearCache();
    cancel.disabled = false;
    progress.max = 1;
    progress.value = 0;
    status.textContent = "Reading…";
    let message;
    try {
      const inputs = dir ? await Promise.all(names.map(name => current(dir,name))) : files;
      if (active !== request) return;
      progress.max = inputs[1].size + inputs[2].size || 1;
      const reopen = () => dir ? current(dir,names[0]) : inputs[0];
      message = await inspect(module,inputs[0],inputs.slice(1),request.signal,target,pin.value,cache,ticket,reopen,timing);
    } catch (error) {
      message = request.signal.aborted ? "Cancelled" :
        dir && error.name === "NotAllowedError" ? "Folder access unavailable. Choose the folder again." :
        dir ? "Folder or file unavailable" : "Load failed";
    } finally { target?.cancel(ticket); }
    if (active !== request) return;
    active = null;
    cancel.disabled = true;
    if (request.signal.aborted && cache?.bytes && request.signal.reason !== "pagehide") {
      saved = {bytes:cache.bytes, file:files[1], pin:pin.value};
      cached.textContent = "Retained " + saved.bytes.length + " unverified prefix bytes";
    }
    if (cache) cache.bytes = null;
    timing.total = performance.now()-timing.start;
    metrics.dataset.stats = JSON.stringify(timing);
    metrics.textContent = timing.total.toFixed(1)+" ms · "+timing.pulls+" pulls · "+
      timing.yield.toFixed(1)+" ms yielding";
    status.textContent = message;
    load.textContent = dir ? "Poll folder" : "Restart";
    load.disabled = pin.disabled = false;
    reuse.disabled = !!dir;
  };
  addEventListener("pagehide", () => {
    clearCache();
    active?.abort("pagehide");
  });
  if (field.files.length) field.onchange();
}
setup().catch(error => { console.error(error); status.textContent = "Module unavailable"; });
