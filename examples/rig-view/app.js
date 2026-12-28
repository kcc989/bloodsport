import {litTarget, litCache} from "./lit.js";

const canvas = document.querySelector("canvas"), label = document.querySelector("footer");
const events = new AbortController(), options = {signal: events.signal};
let device, app, target, request, cache;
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
  cache?.evict("scene");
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
  const params = new URLSearchParams(location.search);
  const shell = params.get("mesh") === "shell", gpu = params.get("skin") !== "cpu";
  const studio = params.get("mesh") === "studio";
  if (studio && !gpu) throw Error("Studio needs compute skinning");
  const knight = studio || ["knight","knight-low"].includes(params.get("mesh"));
  const shadowSize = Number(params.get("shadow") ?? 1024);
  const frames = shell ? 240 : 120, limit = shell || knight ? 10280 : 2048;
  if (shell) document.querySelector("header").lastChild.textContent = "Flex study";
  if (knight) document.querySelector("header").lastChild.textContent = "KayKit / Run";
  const name = studio ? "knight" : knight ? params.get("mesh") : shell ? "shell" : "robot";
  const glb = new Uint8Array(await (await fetch("./"+name+".glb")).arrayBuffer());
  const atlas = knight ? {width: 1024, height: 1024,
    rgba: new Uint8Array(await (await fetch("./knight.rgba")).arrayBuffer())} : undefined;
  if (studio && params.has("bgra")) {
    atlas.format = "bgra8unorm";
    const bytes = atlas.rgba;
    for (let i=0; i<bytes.length; i+=4) {
      const red = bytes[i];
      bytes[i] = bytes[i+2];
      bytes[i+2] = red;
    }
  }
  const src = alloc(glb.length), bind = alloc(limit*48), poses = alloc(frames*64*48);
  const indices = alloc(65536*4), counts = alloc(12), view = alloc(112);
  new Uint8Array(app.memory.buffer, src, glb.length).set(glb);
  const args = [src, glb.length, knight ? 50 : shell ? 0 : 11, bind, limit, poses, frames*64, indices, 65536, counts, 3];
  if (!(knight ? (studio ? app.rig_smooth : app.rig_textured)(...args, 0.8) : app.rig_load(...args)))
    throw Error("Rig load failed");
  if (shell && params.get("lod") === "1") {
    if (!app.rig_preview(bind, limit, indices, 65536, counts, 3)) throw Error("LOD rejected");
    document.querySelector("header").lastChild.textContent = "Flex study / LOD 1";
  }
  const [nv, ni, nj] = new Uint32Array(app.memory.buffer, counts, 3);
  const vertices = alloc(((gpu ? 0 : nv*50)+4)*16), joints = alloc(gpu ? 50*nj*48 : 48);
  const lighting = studio ? alloc(3232) : 0;
  let flags = 7;
  cache = litCache(device, 1);
  const shader = await (await fetch("./lit.wgsl")).text();
  const open = initialLimit => litTarget(canvas, device, shader,
    new Uint32Array(app.memory.buffer, indices, ni+6), nv, 50, ni, 4, {
      smooth: studio, filter: studio ? "linear" : "nearest",
      cull: params.get("cull") ?? "none", blend: params.get("blend") ?? "over",
      address: params.has("bgra") ? "repeat" : "clamp-to-edge",
      overlay: params.has("overlay"),
      shadowSize, atlas, cache, revision: "scene", initialLimit, frameLimit: 9<<20,
      joints: gpu ? nj : 0, bind: new Uint8Array(app.memory.buffer, bind, nv*48),
    });
  target = await open(6<<20);
  if (params.has("probe")) {
    if (!target.initialBytes || cache.evict("scene")) throw Error("Cache ownership");
    target.close();
    target = await open(0);
    if (target.initialBytes) throw Error("Repeated mesh transfer");
  }
  device.addEventListener("uncapturederror", e => close(e.error));
  device.lost.then(close);
  window.addEventListener("pagehide", () => close(), {once:true});
  let count = 1, pan = 0, x = 0.36, tick = 0, playing = true, shadows = true;
  const buttons = document.querySelectorAll("button");
  for (const button of buttons) button.addEventListener("click", () => {
    count = Number(button.textContent);
    for (const b of buttons) b.setAttribute("aria-pressed", String(b === button));
  }, options);
  const status = () => {
    label.textContent = (playing ? "Move to orbit · Click to scrub" : "Move to scrub · Click to play") +
      (gpu ? " · GPU skin" : " · CPU skin") + " · S shadows " + (shadows ? "on" : "off") + " · " + (adapter.info.architecture || adapter.info.vendor);
  };
  canvas.addEventListener("click", () => { playing = !playing; status(); }, options);
  canvas.addEventListener("pointermove", e => {
    if (playing) x = 2 * e.clientX / canvas.clientWidth - 1;
    else tick = Math.floor(frames * e.clientX / canvas.clientWidth);
  }, options);
  window.addEventListener("keydown", e => {
    if (e.code === "ArrowLeft") pan = Math.max(-12, pan-1);
    if (e.code === "ArrowRight") pan = Math.min(12, pan+1);
    if (studio && !e.repeat) flags ^= ({KeyD:1, KeyP:2, KeyT:4}[e.code] ?? 0);
    if (e.code === "Home") pan = 0;
    if (e.code === "KeyS" && !e.repeat) { shadows = !shadows; status(); }
  }, options);
  status();
  function pump(ms) {
    try {
      if (playing) tick = Math.floor(ms * 0.06) % frames;
      const w = canvas.clientWidth, h = canvas.clientHeight, n = (gpu ? 0 : nv * count) + 4;
      if (app.rig_batch(bind, nv, poses, frames*nj, vertices, n, view, 1, joints, gpu ? 50*nj : 1, tick, count, w, h, x, shadows, gpu, pan)) {
        const bytes = studio ? app.rig_lights(view,1,lighting,1,tick,flags) : 112;
        const mem = app.memory.buffer;
        const visible = new Uint32Array(mem, view + 100, 1)[0];
        target.submit(w, h, new Uint8Array(mem, studio ? lighting : view, bytes),
          new Uint8Array(mem, vertices, ((gpu ? 0 : visible*nv)+4)*16),
          gpu ? new Uint8Array(mem, joints, visible*nj*48) : null);
      } else if (w && h) throw Error("Skinning failed");
      request = requestAnimationFrame(pump);
    } catch (error) { close(error); }
  }
  request = requestAnimationFrame(pump);
}
start().catch(close);
