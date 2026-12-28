import {litShader,litTarget} from "./lit.js";

async function bytes(path) {
  const response=await fetch(path);
  if(!response.ok) throw Error("Missing fixture "+path);
  return new Uint8Array(await response.arrayBuffer());
}

async function run() {
  const {instance}=await WebAssembly.instantiateStreaming(fetch("reader.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const adapter=await navigator.gpu.requestAdapter();
  const device=await adapter.requestDevice();
  const code=await litShader();
  const canvas=document.querySelector("canvas").getContext("2d");
  const n=23322,indices=Uint32Array.from({length:n},(_,i)=>i);
  const palette=new Uint8Array(new Float32Array([1,0,0,0,0,1,0,0,0,0,1,0]).buffer);
  async function map(name,format="rgba8unorm") {
    return {width:2048,height:2048,rgba:await bytes(name+".rgba"),format};
  }
  const atlas=await map("BaseColor","rgba8unorm-srgb");
  const normal=await map("Normal"),metallicRoughness=await map("OcclusionRoughnessMetallic");
  try {
    for(let i=0;i<2;i++) {
      const owned=[];
      function alloc(size) {
        const p=app.blood_alloc(size,16)>>>0;
        if(!p) throw Error("Allocation failed");
        owned.push([p,size]);
        return p;
      }
      function put(data) {
        const p=alloc(data.length);
        new Uint8Array(app.memory.buffer,p,data.length).set(data);
        return [p,data.length];
      }
      let target;
      try {
        const json=put(await bytes(i+".json")),bin=put(await bytes(i+".bin"));
        const rows=alloc(48*n),frames=alloc(64*n),packet=alloc(544);
        const plan=allow=>app.paint_plan(...json,...bin,i+1,allow,rows,12*n,frames,16*n,packet,1);
        if(plan(0)) throw Error("Occlusion omitted without opt-in");
        const size=plan(1);
        const expected=await bytes(i+".frame");
        const memory=app.memory.buffer;
        const constants=new Uint8Array(memory,packet,size);
        if(size!==expected.length||constants.some((v,k)=>v!==expected[k])) throw Error("Packet mismatch");
        const surface=document.createElement("canvas");
        target=await litTarget(surface,device,code,indices,n,1,n,0,{
          bind:new Uint8Array(memory,rows,48*n),frames:true,joints:1,morph:new Float32Array(memory,frames,16*n),
          shadowSize:256,filter:"linear",address:"repeat",atlas,normal,metallicRoughness,emissive:atlas,
          initialLimit:96<<20,frameLimit:2048
        });
        if(!target.submit(384,384,constants,new Uint8Array(),palette,new Float32Array([0])))
          throw Error("Frame rejected");
        canvas.drawImage(surface,i*384,0);
        await device.queue.onSubmittedWorkDone();
      } finally {
        target?.close();
        for(const [p,size] of owned) app.blood_free(p,size);
      }
    }
  } finally {device.destroy();}
}
run().then(()=>window.result="ok",e=>window.result=String(e));
