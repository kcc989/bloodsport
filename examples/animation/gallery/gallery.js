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
  const textures = new Map(), targets = [], metrics = {adapter:adapter.info.architecture,batches:[],peak:0};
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
  const testing=location.search==="?test";
  function allocate(size,input) {
    const ptr=app.blood_alloc(size,16)>>>0;
    if(!ptr) throw Error("Allocation failed");
    if(input) new Uint8Array(app.memory.buffer,ptr,size).set(new Uint8Array(input));
    return ptr;
  }
  const times=allocate(200);
  function evaluate(item,phase) {
    new Float32Array(app.memory.buffer,times,1)[0]=phase;
    if(!app.sample(item.key,times,1,item.weight,item.v,item.n)) throw Error("Invalid sample");
    return new Float32Array(app.memory.buffer,item.v,item.n*8);
  }
  function benchmark(item,count) {
    const bytes=count*item.n*32, out=allocate(bytes), costs=[];
    try {
      let startBytes;
      for(let frame=0;frame<110;frame++) {
        const phases=new Float32Array(app.memory.buffer,times,count);
        for(let i=0;i<count;i++) phases[i]=(frame/119+i/count)%1;
        if(frame===10) startBytes=app.memory.buffer.byteLength;
        const start=performance.now();
        if(!app.sample(item.key,times,count,item.weight,out,item.n*count)) throw Error("Invalid batch");
        if(frame>=10) costs.push(performance.now()-start);
      }
      costs.sort((a,b)=>a-b);
      metrics.batches.push({count,bytes,startBytes,endBytes:app.memory.buffer.byteLength,
        p50:(costs[49]+costs[50])/2,p95:costs[94],p99:costs[98]});
    } finally {app.blood_free(out,bytes);}
  }
  const canvases=[...document.querySelectorAll("canvas")];
  for(const [job,item] of items.entries()) {
    const [mesh,motion]=await Promise.all([read(job+".mesh"),read(job+".motion")]);
    const a=allocate(mesh.byteLength,mesh), b=allocate(motion.byteLength,motion), ix=allocate(item.m*4);
    let indices;
    try {
      item.key=app.retain_clip(a,mesh.byteLength,b,motion.byteLength,job,ix,item.m);
      if(!item.key) throw Error("Rejected job "+job);
      indices=new Uint32Array(app.memory.buffer,ix,item.m).slice();
    } finally {
      app.blood_free(a,mesh.byteLength);app.blood_free(b,motion.byteLength);app.blood_free(ix,item.m*4);
    }
    item.v=allocate(item.n*32);
    if(testing) {
      const ref=await read(job+".ref");
      for(let k=0;k<=10;k++) {
        const data=evaluate(item,k/10);
        new Float32Array(ref,k*item.n*32,item.n*8).forEach((x,i)=>{
          metrics.peak=Math.max(metrics.peak,Math.abs(x-data[i]));
        });
      }
      if(!(metrics.peak<1e-4)||!new Uint32Array(ref,item.n*32*11).every((x,i)=>x===indices[i]))
        throw Error("Native comparison failed");
      if(job===0) for(const n of [1,10,50]) benchmark(item,n);
    }
    const {width,height,rgba}=await texture(item.texture);
    const target=await meshTarget(canvases[job],device,shader,{vertices:evaluate(item,0),indices,
      material:{width,height,tint:new Float32Array(item.tint)},rgba});
    targets.push(target);
    const [x,z]=job===1?[.42,-.9075]:[.8,-.6];
    item.camera=new Float32Array([x,0,z,3.2,z*.25,.9682,-x*.25,1.7,z*.9682,-.25,-x*.9682,.1,-z*4.841,1.25,x*4.841,20]);
    if(testing) {
      for(const bad of [new Float32Array(0),new Float32Array(item.n*8).fill(NaN)]) {
        try {target.update(bad);throw Error("Accepted malformed update");}
        catch(e) {if(!(e instanceof RangeError)) throw e;}
      }
    }
  }
  const slider=el("input");
  let active=true, closed=false, playing=false, ticket, epoch, serial=Promise.resolve();
  metrics.draws=0;
  async function draw(phase) {
    if(closed) return;
    const blend=active;
    for(const [job,item] of items.entries()) {
      const data=evaluate(item,!blend&&job<2?0:phase);
      for(let i=0;i<data.length;i+=8) for(let k=0;k<3;k++)
        data[i+k]=(data[i+k]-item.center[k])*item.scale;
      targets[job].update(data);
      if(!targets[job].submit(320,600,item.camera)) throw Error("Draw rejected");
    }
    await device.queue.onSubmittedWorkDone();
    metrics.draws++;
    el("output").textContent="Phase "+phase.toFixed(3);
    el("#blend").textContent=blend?"Hold first skeletal pose":"Follow skeletal clips";
    window.displayed=phase;window.blended=blend;
  }
  // Only schedule another submission after the current GPU work completes.
  let dirty=false, busy=false;
  function schedule() {
    if(closed) return;
    dirty=true;
    if(busy) return;
    busy=true;
    serial=serial.then(async()=>{
      while(dirty&&!closed) {dirty=false;await draw(+slider.value);}
      busy=false;
      if(playing&&!closed) ticket=requestAnimationFrame(tick);
    }).catch(report);
  }
  function tick(now) {
    if(!playing||closed) return;
    slider.value=((now-epoch)/4000+1)%1;
    schedule();
  }
  function pause() {
    playing=false;cancelAnimationFrame(ticket);el("#play").textContent="Play";
  }
  el("#play").onclick=()=>{
    if(playing) return pause();
    playing=true;epoch=performance.now()-4000*Number(slider.value);
    el("#play").textContent="Pause";schedule();
  };
  slider.oninput=()=>{pause();schedule();};
  el("#blend").onclick=()=>{active=!active;cancelAnimationFrame(ticket);schedule();};
  el("#next").onclick=()=>{pause();slider.value=.5;schedule();};
  window.release=async()=>{
    if(closed) return;
    closed=true;pause();await serial;
    targets.forEach(t=>t.close());
    for(const item of items) {
      app.release_clip(item.key);app.blood_free(item.v,item.n*32);
    }
    app.blood_free(times,200);textures.clear();items.length=0;device.destroy();
  };
  window.addEventListener("pagehide",window.release,{once:true});
  serial=draw(0);await serial;
  el("#status").textContent="2 skins at 80% clip blend · 3 morph meshes · "+textures.size+" shared image sources";
  window.metrics=metrics;window.ready=true;
}
function report(e) {window.failure=true;el("#status").textContent=e.message;console.error(e);}
boot().catch(report);
