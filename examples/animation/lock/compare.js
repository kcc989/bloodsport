import {meshTarget} from "./mesh.js";

async function load(path, env={}) {
  const {instance} = await WebAssembly.instantiateStreaming(fetch(path),{env});
  instance.exports.__wasm_call_ctors?.();
  return instance.exports;
}

export async function compare(name,n,index) {
  const split = index >= 6, transfer = index >= 4, terrain = index >= 2, size = terrain ? 240 : 200, bytes = size*4;
  const app = await load("lock.wasm",await load("solver.wasm"));
  const data = new Uint8Array(await (await fetch(name+".glb")).arrayBuffer());
  const expected = await (await fetch(name+(split ? "-split.ref" : transfer ? "-transfer.ref" : terrain ? "-terrain.ref" : ".ref"))).arrayBuffer();
  const owned = [];
  function alloc(size) {
    const ptr = app.blood_alloc(size,16) >>> 0;
    if (!ptr) throw Error("allocation failed");
    owned.push([ptr,size]);
    return ptr;
  }
  const input = alloc(data.length), trace = alloc(bytes), draw = alloc(n*64), ids = alloc(65536*4);
  new Uint8Array(app.memory.buffer,input,data.length).set(data);
  const run = (cycles,output) => app.lock_trace(input,data.length,index,cycles,trace,size,draw,output,ids,65536);
  const count = run(1,2*n);
  if (!count || expected.byteLength !== bytes+n*64+count*4) throw Error("record layout mismatch");
  const times = [];
  for (let i=0;i<7;i++) {
    const start = performance.now();
    if (run(20,0) !== count) throw Error("timing batch rejected");
    times.push((performance.now()-start)*1000/400);
  }
  const us = times.sort((a,b)=>a-b)[3];
  const results = new Float32Array(app.memory.buffer,trace,size);
  const geometry = new Float32Array(app.memory.buffer,draw,n*16);
  const indices = new Uint32Array(app.memory.buffer,ids,count);
  if (!new Uint32Array(expected,bytes+n*64).every((x,i)=>x===indices[i])) throw Error("indices differ");
  let maxError = 0;
  for (const [offset,values] of [[0,results],[bytes,geometry]]) {
    new Float32Array(expected,offset,values.length).forEach((v,i)=>{
      maxError = Math.max(maxError,Math.abs(v-values[i]));
    });
  }
  const maximum = j => Math.max(...results.subarray(0,200).filter((_,i)=>i%10===j));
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
    const frame = transfer ? 14 : terrain ? 10 : 19;
    for (let j=0;j<(terrain?2:1);j++) {
      const offset = 10*frame+4+2*j;
      const x = results[offset], z = results[offset+1], depth = 2.4-0.6*x-0.8*z;
      const y = terrain ? results[200+frame*2+j] : 0;
      const original = canvas.parentElement.querySelector("i");
      const marker = j ? canvas.parentElement.appendChild(original.cloneNode()) : original;
      marker.style.left = (256+512*(0.8*x-0.6*z)/depth)+"px";
      marker.style.top = (256+512*(0.75-y)/depth)+"px";
    }
  }
  if (terrain) {
    document.querySelector("header span").textContent = split ? "Split decks · Frame 15 of 20 · Peak error at full weight" : transfer ? "Support change · Frame 15 of 20 · Peak error at full weight" : "Rotating slope · Frame 11 of 20 · Peak error during full contact";
    document.querySelector("section").firstChild.textContent = "Sampled pose ";
    document.querySelectorAll("section")[1].firstChild.textContent = "Root adjustment and two-foot IK ";
    for (let j=0;j<2;j++) {
      const expectedWeights = split ? [.15625,.5,.84375,...Array(13).fill(1),.84375,.5,.15625,0] : transfer ?
        [.15625,.5,.84375,1,1,.84375,.5,.15625,0,.15625,.5,.84375,1,1,1,1,.84375,.5,.15625,0] : [0.15625,0.5,0.84375,...Array(9).fill(1),0.84375,0.5,0.15625];
      for (let k=0;k<20;k++) {
        if (results[10*k+8+j] !== (expectedWeights[transfer?k:k-j*4] ?? 0)) throw Error("fade mismatch");
      }
    }
  }
  if (transfer) {
    const chart = document.createElement("section");
    chart.style.cssText = "margin:18px 0 0;gap:5px;align-items:end";
    chart.innerHTML = '<div style="width:205px">Contact weight<br><b>Root drop / 40 mm</b></div>';
    for (let k=0;k<20;k++) {
      const drop = results[10*k+3];
      if (Math.abs(drop-(k?results[10*k-7]:0)) > 0.010001) throw Error("root jump");
      const label = split ? (k===0?"A":k===8?"B":k===16?"off":k) : k===5?"lost":k===7?"new":k===9?"lock":k===16?"off":k;
      chart.innerHTML += '<div style="flex:1;text-align:center;color:#98b6c3;font-size:13px">'+
        '<div style="display:flex;align-items:end;justify-content:center;gap:3px;height:54px;border-bottom:1px solid #456">'+
        '<div style="background:#54dbba;width:10px;height:'+50*results[k*10+8]+'px"></div>'+
        '<div style="background:#ffb968;width:10px;height:'+1250*drop+'px"></div></div>'+label+'</div>';
    }
    document.querySelector("footer").before(chart);
  }
  await device.queue.onSubmittedWorkDone();
  owned.forEach(([p,size])=>app.blood_free(p,size));
  document.querySelector("h1").textContent = name;
  document.querySelector("#before").textContent = (unlocked*1000).toFixed(1)+" mm";
  document.querySelector("#after").textContent = transfer ? (drift*1000).toFixed(1)+" mm" : (drift*1000000).toFixed(2)+" µm";
  window.release = () => {targets.forEach(t=>t.close());device.destroy();};
  return {us,maxError,unlocked,drift,...(terrain ? {axis:length,drop:socket} : {length,socket}),adapter:adapter.info.architecture};
}
