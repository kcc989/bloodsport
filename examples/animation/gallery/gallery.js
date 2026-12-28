import {meshTarget} from "./mesh.js";

const el = selector=>document.querySelector(selector);
const read = async path=>{
  const response = await fetch(path);
  if (!response.ok) throw Error(path+" unavailable");
  return response.arrayBuffer();
};

async function boot() {
  const adapter = await navigator.gpu.requestAdapter();
  const device = await adapter.requestDevice();
  const shader = await (await fetch("mesh.wgsl")).text();
  const {instance} = await WebAssembly.instantiateStreaming(fetch("gallery.wasm"));
  const app = instance.exports;
  app.__wasm_call_ctors?.();
  const items = await (await fetch("jobs.json")).json();
  const count = 9, phases = Float32Array.from({length:count},(_,i)=>i/(count-1));
  const textures = new Map(), targets = [], metrics = {adapter:adapter.info.architecture,ms:[],peak:0};
  async function texture(path) {
    if(!path) return {width:1,height:1,rgba:new Uint8Array([245,245,245,255])};
    if(!textures.has(path)) {
      const bitmap = await createImageBitmap(new Blob([await read(path)]));
      const {width,height} = bitmap;
      try {
        const ctx = new OffscreenCanvas(width,height).getContext("2d");
        ctx.drawImage(bitmap,0,0);
        textures.set(path,{width,height,rgba:new Uint8Array(ctx.getImageData(0,0,width,height).data.buffer)});
      } finally {bitmap.close();}
    }
    return textures.get(path);
  }
  function sample(job,item,mesh,motion) {
    const owned = [];
    function allocate(size,input) {
      const ptr = app.blood_alloc(size,16)>>>0;
      if(!ptr) throw Error("Allocation failed");
      owned.push([ptr,size]);
      if(input) new Uint8Array(app.memory.buffer,ptr,size).set(new Uint8Array(input));
      return ptr;
    }
    try {
      const a = allocate(mesh.byteLength,mesh), b = allocate(motion.byteLength,motion);
      const times = allocate(phases.byteLength,phases.buffer);
      const v = allocate(item.n*count*32), ix = allocate(item.m*4);
      const start = performance.now();
      if(!app.sample(a,mesh.byteLength,b,motion.byteLength,job,times,count,item.weight,v,item.n*count,ix,item.m))
        throw Error("Rejected job "+job);
      metrics.ms.push(performance.now()-start);
      item.frames = new Float32Array(app.memory.buffer,v,item.n*8*count).slice();
      item.indices = new Uint32Array(app.memory.buffer,ix,item.m).slice();
    } finally {for(const [p,size] of owned) app.blood_free(p,size);}
  }
  for(const [job,item] of items.entries()) {
    const [mesh,motion] = await Promise.all([read(job+".mesh"),read(job+".motion")]);
    sample(job,item,mesh,motion);
    if(location.search==="?test") {
      const ref = await read(job+".ref");
      const expected = new Float32Array(ref,0,item.frames.length);
      expected.forEach((x,i)=>{metrics.peak=Math.max(metrics.peak,Math.abs(x-item.frames[i]));});
      if(!(metrics.peak<1e-4) || !new Uint32Array(ref,expected.byteLength).every((x,i)=>x===item.indices[i]))
        throw Error("Native comparison failed");
    }
    item.map = await texture(item.texture);
    // Fit once for the entire clip and retain that projection during scrubbing.
    const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];
    for(let i=0;i<item.frames.length;i+=8) for(let k=0;k<3;k++) {
      lo[k]=Math.min(lo[k],item.frames[i+k]);hi[k]=Math.max(hi[k],item.frames[i+k]);
    }
    const scale=[3.6,2.1,1.48,1.8,1.8][job]/Math.max(...hi.map((x,k)=>x-lo[k]));
    for(let i=0;i<item.frames.length;i+=8) for(let k=0;k<3;k++)
      item.frames[i+k]=(item.frames[i+k]-(hi[k]+lo[k])/2)*scale;
  }
  const canvases = [...document.querySelectorAll("canvas")];
  const slider = el("input");
  let pending, active = true, closed = false, serial = Promise.resolve();
  async function draw(index,blend) {
    if(closed) return;
    for(const [job,item] of items.entries()) {
      const frame = !blend&&job<2?0:index;
      if(targets[job]?.frame===frame) continue;
      targets[job]?.close();
      const {width,height,rgba} = item.map;
      const vertices = item.frames.subarray(frame*item.n*8,(frame+1)*item.n*8);
      const target = await meshTarget(canvases[job],device,shader,{vertices,indices:item.indices,
        material:{width,height,tint:new Float32Array(item.tint)},rgba});
      targets[job]=target;
      target.frame=frame;
      const right = job===1 ? [.42,0,-.9075] : [.8,0,-.6];
      const [x,,z] = right;
      const camera = new Float32Array([x,0,z,3.2,z*.25,.9682,-x*.25,1.7,z*.9682,-.25,-x*.9682,.1,-z*4.841,1.25,x*4.841,20]);
      if(!target.submit(320,600,camera)) throw Error("Draw rejected");
    }
    await device.queue.onSubmittedWorkDone();
    el("output").textContent="Phase "+(index/8).toFixed(3);
    el("#blend").textContent=blend?"Hold first skeletal pose":"Follow skeletal clips";
    window.displayed=index; window.blended=blend;
  }
  function schedule() {
    if (closed) return;
    const queued=!!pending;
    pending=[+slider.value,active];
    if (queued) return;
    serial=serial.then(async()=>{
      while(pending) {const next=pending;await draw(...next);if(pending===next) pending=null;}
    }).catch(report);
  }
  slider.oninput=schedule;
  el("#blend").onclick=()=>{active=!active;schedule();};
  el("#next").onclick=()=>{slider.value=4;schedule();};
  window.release=async()=>{
    if(closed) return;
    closed=true;await serial;targets.forEach(t=>t.close());textures.clear();items.length=0;device.destroy();
  };
  window.addEventListener("pagehide",window.release,{once:true});
  serial=draw(0,true);
  await serial;
  el("#status").textContent="2 skins at 80% clip blend · 3 morph meshes · "+textures.size+" shared image sources";
  window.metrics=metrics;window.ready=true;
}
function report(e) {window.failure=true;el("#status").textContent=e.message;console.error(e);}
boot().catch(report);
