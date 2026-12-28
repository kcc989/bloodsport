import {meshTarget} from "./mesh.js";

const canvas = document.querySelector("canvas");
const slider = document.querySelector("input");
const status = document.querySelector("output");
const label = document.querySelector("#adapter");
const n = 10280, m = 61440;
const allocations = [];
let device, app, target, stopped = false;
function stop(error) {
  if (stopped) return;
  stopped = true;
  slider.disabled = true;
  target?.close();
  for (const [p, size] of allocations) app.blood_free(p, size);
  device?.destroy();
  if (error) status.textContent = error.message;
}
function alloc(size) {
  const p = app.blood_alloc(size, 16) >>> 0;
  if (!p) throw Error("WASM allocation failed");
  allocations.push([p, size]);
  return p;
}
async function start() {
  const adapter = await navigator.gpu?.requestAdapter();
  if (!adapter) throw Error("WebGPU unavailable");
  device = await adapter.requestDevice();
  device.addEventListener("uncapturederror", e => stop(e.error));
  device.lost.then(stop);
  label.textContent = "WebGPU / " + (adapter.info.architecture || adapter.info.description || adapter.info.vendor);
  const {instance} = await WebAssembly.instantiateStreaming(fetch("./skin.wasm"));
  app = instance.exports;
  app.__wasm_call_ctors?.();
  const glb = new Uint8Array(await (await fetch("./coil.glb")).arrayBuffer());
  const code = await (await fetch("./mesh.wgsl")).text();
  const data = alloc(glb.length), vertices = alloc(n*32), indices = alloc(m*4), sum = alloc(4);
  new Uint8Array(app.memory.buffer, data, glb.length).set(glb);
  const rgba = new Uint8Array(64*4);
  for (let i=0; i<64; i++) {
    rgba.set(i%4 === 0 ? [18,74,91,255] : i<4 || i>=60 ? [247,156,70,255] : [73,220,196,255], i*4);
  }
  const material = {width:64, height:1, tint:new Float32Array([1,1,1,1])};
  function draw() {
    if (!target || stopped) return;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    const camera = new Float32Array([1,0,0,2, 0,1,0,2*w/h, 0,0,-1,0.1, 0,0,5,30]);
    target.submit(w,h,camera);
  }
  // The indexed host owns immutable vertex uploads. Replace the target only
  // on committed time changes. Coalesce newer selections while preparing it.
  let busy = false;
  async function select() {
    if (busy || stopped) return;
    busy = true;
    try {
      do {
        const time = slider.value;
        if (!app.skin_batch(data,glb.length,Number(time),1,1,vertices,n,indices,m,sum,1))
          throw Error("Skin batch rejected");
        target?.close();
        target = null;
        target = await meshTarget(canvas,device,code,{
          vertices:new Float32Array(app.memory.buffer,vertices,n*8),
          indices:new Uint32Array(app.memory.buffer,indices,m),material,rgba,
        });
        if (stopped) { target.close(); return; }
        draw();
        status.textContent = Number(time).toFixed(2) + " s";
        if (slider.value === time) break;
      } while (!stopped);
    } catch (error) { stop(error); }
    finally { busy = false; }
  }
  slider.addEventListener("change",select);
  window.addEventListener("resize",draw);
  window.addEventListener("pagehide",() => stop(),{once:true});
  await select();
}
start().catch(stop);
