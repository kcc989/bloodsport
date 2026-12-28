import {meshTarget} from "./mesh.js";

const canvas = document.querySelector("canvas");
const footer = document.querySelector("footer");
const events = new AbortController();
let device, app, target, request;
const blocks = [];
function alloc(size) {
  const ptr = app.blood_alloc(size, 16) >>> 0;
  if (!ptr) throw Error("WASM allocation failed");
  blocks.push([ptr, size]);
  return ptr;
}
function stop(error) {
  if (events.signal.aborted) return;
  events.abort();
  cancelAnimationFrame(request);
  target?.close();
  for (const [ptr, size] of blocks) app.blood_free(ptr, size);
  device?.destroy();
  if (error) footer.textContent = error.message;
}
async function start() {
  const adapter = await navigator.gpu?.requestAdapter();
  if (!adapter) throw Error("WebGPU adapter unavailable");
  device = await adapter.requestDevice();
  const {instance} = await WebAssembly.instantiateStreaming(fetch("./mesh.wasm"));
  app = instance.exports;
  app.__wasm_call_ctors?.();
  const glb = new Uint8Array(await (await fetch("./cube.glb")).arrayBuffer());
  const src = alloc(glb.length), vertex = alloc(24 * 32), index = alloc(36 * 4);
  const info = alloc(8), mat = alloc(24), pixels = alloc(4096), camera = alloc(64);
  new Uint8Array(app.memory.buffer, src, glb.length).set(glb);
  if (!app.mesh_decode(src, glb.length, vertex, 24, index, 36, info, 1))
    throw Error("GLB rejected or mesh exceeds fixture capacity");
  if (!app.mesh_material(mat, 1, pixels, 4096)) throw Error("Material rejected");
  const memory = app.memory.buffer;
  const [nv, ni] = new Uint32Array(memory, info, 2);
  const [width, height] = new Uint32Array(memory, mat + 16, 2);
  target = await meshTarget(canvas, device, await (await fetch("./mesh.wgsl")).text(), {
    vertices: new Float32Array(memory, vertex, nv * 8),
    indices: new Uint32Array(memory, index, ni),
    material: {width, height, tint: new Float32Array(memory, mat, 4)},
    rgba: new Uint8Array(memory, pixels, 4096),
  });
  footer.textContent = "Move to orbit · " + ni / 3 + " triangles · WebGPU / " +
    (adapter.info.architecture || adapter.info.description || adapter.info.vendor);
  let pointer;
  canvas.addEventListener("pointermove", e => { pointer = e; }, {signal: events.signal});
  window.addEventListener("pagehide", () => stop(), {once: true});
  device.addEventListener("uncapturederror", e => stop(e.error));
  device.lost.then(stop);
  function pump() {
    try {
      const w = canvas.clientWidth, h = canvas.clientHeight;
      const ok = app.mesh_camera(camera, 1, w, h, pointer?.clientX ?? w * 0.82, pointer?.clientY ?? h * 0.14);
      if (ok) target.submit(w, h, new Float32Array(app.memory.buffer, camera, 16));
      else if (w && h) throw Error("Camera rejected");
      request = requestAnimationFrame(pump);
    } catch (error) { stop(error); }
  }
  pump();
}
start().catch(stop);
