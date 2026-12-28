import {litTarget} from "./lit.js";

const canvas = document.querySelector("canvas"), label = document.querySelector("footer");
const events = new AbortController(), options = {signal: events.signal};
let device, app, target, request;
const blocks = [];
function alloc(n) {
  const p = app.blood_alloc(n, 16) >>> 0;
  if (!p) throw Error("WASM allocation failed");
  blocks.push([p, n]);
  return p;
}
function close(error) {
  if (events.signal.aborted) return;
  events.abort();
  cancelAnimationFrame(request);
  target?.close();
  for (const [p, n] of blocks) app.blood_free(p, n);
  device?.destroy();
  if (error) label.textContent = error.message;
}
async function start() {
  const adapter = await navigator.gpu?.requestAdapter();
  if (!adapter) throw Error("WebGPU adapter unavailable");
  device = await adapter.requestDevice();
  const {instance} = await WebAssembly.instantiateStreaming(fetch("./rig.wasm"));
  app = instance.exports;
  app.__wasm_call_ctors?.();
  const glb = new Uint8Array(await (await fetch("./robot.glb")).arrayBuffer());
  const src = alloc(glb.length), bind = alloc(2048*48), poses = alloc(120*64*48);
  const indices = alloc(16384*4), counts = alloc(12), view = alloc(112);
  new Uint8Array(app.memory.buffer, src, glb.length).set(glb);
  if (!app.rig_load(src, glb.length, 11, bind, 2048, poses, 120*64, indices, 16384, counts, 3))
    throw Error("Rig load failed");
  const [nv, ni, nj] = new Uint32Array(app.memory.buffer, counts, 3);
  const vertices = alloc((nv*50+4)*16);
  target = await litTarget(canvas, device, await (await fetch("./lit.wgsl")).text(),
    new Uint32Array(app.memory.buffer, indices, ni+6), nv, 50, ni, 4);
  device.addEventListener("uncapturederror", e => close(e.error));
  device.lost.then(close);
  window.addEventListener("pagehide", () => close(), {once:true});
  let count = 1, x = 0.36, tick = 0, playing = true, shadows = true;
  const buttons = document.querySelectorAll("button");
  for (const button of buttons) button.addEventListener("click", () => {
    count = Number(button.textContent);
    for (const b of buttons) b.setAttribute("aria-pressed", String(b === button));
  }, options);
  const status = () => {
    label.textContent = (playing ? "Move to orbit · Click to scrub" : "Move to scrub · Click to play") +
      " · S shadows " + (shadows ? "on" : "off") + " · " + (adapter.info.architecture || adapter.info.vendor);
  };
  canvas.addEventListener("click", () => { playing = !playing; status(); }, options);
  canvas.addEventListener("pointermove", e => {
    if (playing) x = 2 * e.clientX / canvas.clientWidth - 1;
    else tick = Math.floor(120 * e.clientX / canvas.clientWidth);
  }, options);
  window.addEventListener("keydown", e => {
    if (e.code === "KeyS" && !e.repeat) { shadows = !shadows; status(); }
  }, options);
  status();
  function pump(ms) {
    try {
      if (playing) tick = Math.floor(ms * 0.06) % 120;
      const w = canvas.clientWidth, h = canvas.clientHeight, n = nv * count + 4;
      if (app.rig_frame(bind, nv, poses, 120*nj, vertices, n, view, 1, tick, count, w, h, x, shadows)) {
        const mem = app.memory.buffer;
        target.submit(w, h, new Uint8Array(mem, view, 112), new Uint8Array(mem, vertices, n*16));
      } else if (w && h) throw Error("Skinning failed");
      request = requestAnimationFrame(pump);
    } catch (error) { close(error); }
  }
  request = requestAnimationFrame(pump);
}
start().catch(close);
