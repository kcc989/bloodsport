import {drawList} from "./list.js";

const canvas = document.querySelector("canvas"), status = document.querySelector("output");
const toggle = document.querySelector("button");
const context = canvas.getContext("webgpu");
let current, generation = 0, stopped = false, progress = 0.25, orbit = 0, debug = true, playing = false;
const read = async path => (await fetch(path)).arrayBuffer();

async function main() {
  const [instance,glb,route,code] = await Promise.all([
    WebAssembly.instantiateStreaming(fetch("map.wasm")),read("cube.glb"),read("path.bin"),
    fetch("list.wgsl").then(r=>r.text()),
  ]);
  const app = instance.instance.exports;
  app.__wasm_call_ctors?.();
  const blocks = [];
  function alloc(n) {
    const p = app.blood_alloc(n,16) >>> 0;
    if (!p) throw Error("Allocation failed");
    blocks.push([p,n]);
    return p;
  }
  const input=alloc(glb.byteLength), path=alloc(route.byteLength), positions=alloc(360);
  const indices=alloc(240), colors=alloc(112), pass=alloc(96), draws=alloc(82*64), lines=alloc(768);
  const f32 = (p,n)=>new Float32Array(app.memory.buffer,p,n);
  const u32 = (p,n)=>new Uint32Array(app.memory.buffer,p,n);
  new Uint8Array(app.memory.buffer,input,glb.byteLength).set(new Uint8Array(glb));
  new Uint8Array(app.memory.buffer,path,route.byteLength).set(new Uint8Array(route));
  if (!app.map_setup(input,glb.byteLength,positions,90,indices,60,colors,7)) throw Error("Mesh import");
  const format = navigator.gpu.getPreferredCanvasFormat();
  function close() {
    if (!current) return;
    const old = current;
    current = null;
    context.unconfigure();
    old.list.close();
    old.device.destroy();
  }
  async function open() {
    const adapter = await navigator.gpu.requestAdapter();
    if (!adapter) throw Error("No WebGPU adapter");
    const device = await adapter.requestDevice();
    let list;
    try {
      list = await drawList(device,code,format,82);
      if (stopped) {list.close(); device.destroy(); return;}
      const meshes = [list.mesh(f32(positions,72),u32(indices,36)),
        list.mesh(f32(positions+288,18),u32(indices+144,24)),list.lines(64)];
      const materials = Array.from({length:7},(_,i)=>list.material(f32(colors+i*16,4)));
      const target = list.target();
      const state = {device,list,meshes,materials,target,dirty:true};
      current = state;
      device.addEventListener("uncapturederror",e=>{if (current === state) fail(e.error);});
      device.lost.then(()=> {
        if (stopped || current !== state) return;
        close();
        status.textContent="Restoring WebGPU";
        open().catch(fail);
      });
      status.textContent = "WebGPU · "+(adapter.info.architecture || adapter.info.vendor)+" · device "+(++generation);
    } catch (error) {
      list?.close();
      device.destroy();
      throw error;
    }
  }
  function fail(error) {
    stopped = true;
    close();
    status.textContent=error.message;
    console.error(error);
  }
  function invalidate() { if (current) current.dirty=true; }
  const events = new AbortController(), options={signal:events.signal};
  canvas.addEventListener("pointermove", e=>{
    progress=e.clientX/canvas.clientWidth;
    playing=false;
    invalidate();
  },options);
  toggle.addEventListener("click",()=>{
    debug=!debug;
    toggle.setAttribute("aria-pressed",String(debug));
    invalidate();
  },options);
  window.addEventListener("keydown",e=>{
    if (e.code==="Space" && e.target!==toggle) playing=!playing;
    if (e.code==="ArrowUp") orbit=Math.min(1,orbit+0.25);
    if (e.code==="ArrowDown") orbit=Math.max(-1,orbit-0.25);
    if (e.code==="KeyR" && current) current.device.destroy();
    invalidate();
  },options);
  window.addEventListener("pagehide",e=>{
    if (e.persisted) return;
    stopped=true;
    events.abort();
    close();
    for (const [p,n] of blocks) app.blood_free(p,n);
  },options);
  let last=0;
  function frame(ms) {
    if (stopped) return;
    if (playing) progress=(progress+Math.min(100,ms-last)/6000)%1;
    last=ms;
    try {
      const w=canvas.clientWidth,h=canvas.clientHeight;
      const state=current;
      if (state && w && h && (playing || state.dirty || state.w!==w || state.h!==h)) {
        const {device,list,target,meshes,materials}=state;
        if (state.w!==w || state.h!==h) {
          target.resize(w,h);
          canvas.width=w; canvas.height=h;
          context.configure({device,format});
          Object.assign(state,{w,h});
        }
        const n=app.map_frame(path,route.byteLength/4,pass,1,draws,82,lines,192,w,h,progress,orbit,debug);
        if (!n) throw Error("Rejected frame");
        if (debug && !state.uploaded) {
          meshes[2].update(f32(lines,6*(route.byteLength/8-1)));
          state.uploaded=true;
        }
        const enc=device.createCommandEncoder();
        list.encode(enc,target,context.getCurrentTexture().createView(),f32(pass,24),u32(draws,n*16),meshes,materials);
        device.queue.submit([enc.finish()]);
        state.dirty=false;
      }
      requestAnimationFrame(frame);
    } catch(error) {fail(error);}
  }
  await open();
  requestAnimationFrame(frame);
}
main().catch(error=>{status.textContent=error.message; console.error(error);});
