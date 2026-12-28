import {meshTarget} from "./mesh.js";

async function load(path, env={}) {
  const {instance} = await WebAssembly.instantiateStreaming(fetch(path),{env});
  instance.exports.__wasm_call_ctors?.();
  return instance.exports;
}

export async function compare(name,n,index) {
  const app = await load("lock.wasm",await load("solver.wasm"));
  const data = new Uint8Array(await (await fetch(name+".glb")).arrayBuffer());
  const expected = await (await fetch(name+".ref")).arrayBuffer();
  const owned = [];
  function alloc(size) {
    const ptr = app.blood_alloc(size,16) >>> 0;
    if (!ptr) throw Error("allocation failed");
    owned.push([ptr,size]);
    return ptr;
  }
  const input = alloc(data.length), trace = alloc(800), draw = alloc(n*64), ids = alloc(65536*4);
  new Uint8Array(app.memory.buffer,input,data.length).set(data);
  const run = (cycles,output) => app.lock_trace(input,data.length,index,cycles,trace,200,draw,output,ids,65536);
  const count = run(1,2*n);
  if (!count || expected.byteLength !== 800+n*64+count*4) throw Error("record layout mismatch");
  const times = [];
  for (let i=0;i<7;i++) {
    const start = performance.now();
    if (run(20,0) !== count) throw Error("timing batch rejected");
    times.push((performance.now()-start)*1000/400);
  }
  const us = times.sort((a,b)=>a-b)[3];
  const results = new Float32Array(app.memory.buffer,trace,200);
  const geometry = new Float32Array(app.memory.buffer,draw,n*16);
  const indices = new Uint32Array(app.memory.buffer,ids,count);
  if (!new Uint32Array(expected,800+n*64).every((x,i)=>x===indices[i])) throw Error("indices differ");
  let maxError = 0;
  for (const [offset,values] of [[0,results],[800,geometry]]) {
    new Float32Array(expected,offset,values.length).forEach((v,i)=>{
      maxError = Math.max(maxError,Math.abs(v-values[i]));
    });
  }
  const maximum = j => Math.max(...results.filter((_,i)=>i%10===j));
  const unlocked = maximum(0), drift = maximum(1), length = maximum(2), socket = maximum(3);
  const adapter = await navigator.gpu.requestAdapter();
  const device = await adapter.requestDevice();
  const code = await (await fetch("mesh.wgsl")).text();
  const targets = [];
  const camera = new Float32Array([0.8,0,-0.6,2,0,1,0,2,-0.6,0,-0.8,0.1,1.44,0.75,1.92,20]);
  for (const [i,canvas] of Array.from(document.querySelectorAll("canvas")).entries()) {
    const vertices = geometry.subarray(i*n*8,(i+1)*n*8);
    const target = await meshTarget(canvas,device,code,{vertices,indices,
      material:{width:1,height:1,tint:new Float32Array([1,1,1,1])},
      rgba:new Uint8Array([76,223,189,255])});
    targets.push(target);
    if (!target.submit(512,512,camera)) throw Error("draw rejected");
    const x = results[194], z = results[195], depth = 2.4-0.6*x-0.8*z;
    const marker = canvas.parentElement.querySelector("i");
    marker.style.left = (256+512*(0.8*x-0.6*z)/depth)+"px";
    marker.style.top = (256+512*0.75/depth)+"px";
  }
  await device.queue.onSubmittedWorkDone();
  owned.forEach(([p,size])=>app.blood_free(p,size));
  document.querySelector("h1").textContent = name;
  document.querySelector("#before").textContent = (unlocked*1000).toFixed(1)+" mm";
  document.querySelector("#after").textContent = (drift*1000000).toFixed(2)+" µm";
  window.release = () => {targets.forEach(t=>t.close());device.destroy();};
  return {us,maxError,unlocked,drift,length,socket,adapter:adapter.info.architecture};
}
