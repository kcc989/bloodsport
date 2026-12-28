import {litShader,litTarget} from "./lit.js";

async function bytes(name) {
  const r=await fetch(name);
  if(!r.ok) throw Error("Missing "+name);
  return new Uint8Array(await r.arrayBuffer());
}

async function run() {
  const {instance}=await WebAssembly.instantiateStreaming(fetch("reader.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const adapter=await navigator.gpu.requestAdapter();
  const device=await adapter.requestDevice();
  const code=await litShader();
  const canvas=document.querySelector("canvas").getContext("2d");
  const indices=new Uint32Array([0,1,2,2,3,0,4,5,6,6,7,4]);
  const palette=new Uint8Array(new Float32Array([1,0,0,0,0,1,0,0,0,0,1,0]).buffer);
  const bind=await bytes("bind"),morph=new Float32Array((await bytes("frames")).buffer);
  const owned=[];
  function put(data) {
    const p=app.blood_alloc(data.length,16)>>>0;
    if(!p) throw Error("Allocation failed");
    owned.push([p,data.length]);
    new Uint8Array(app.memory.buffer,p,data.length).set(data);
    return [p,data.length];
  }
  try {
    const bin=put(await bytes("CompareAlphaCoverage.bin"));
    const [ptr]=put(new Uint8Array(608));
    for(let i=0;i<6;i++) {
      const json=put(await bytes(i+".json"));
      const n=app.mask_plan(...json,...bin,ptr,1);
      const expected=await bytes(i+".frame"),packet=new Uint8Array(app.memory.buffer,ptr,n);
      if(n!==608||packet.some((v,k)=>v!==expected[k])) throw Error("Cutout packet mismatch");
      const surface=document.createElement("canvas");
      const width=i===5?128:1024;
      const target=await litTarget(surface,device,code,indices,8,1,12,0,{
        bind,morph,joints:1,frames:true,cutouts:true,shadowSize:1024,
        normal:{width:1,height:1,rgba:new Uint8Array([255,255,255,255])},
        atlas:{width,height:width,rgba:await bytes(width+".rgba"),format:"rgba8unorm-srgb"},
        initialLimit:16<<20,frameLimit:2048
      });
      try {
        const submit=data=>target.submit(512,256,data,new Uint8Array(),palette,new Float32Array([0]));
        const invalid=packet.slice();
        new DataView(invalid.buffer).setFloat32(576,NaN,true);
        for(const bad of [invalid,packet.slice(0,604)]) {
          try { submit(bad); throw Error("Malformed frame accepted"); }
          catch(e) { if(!(e instanceof RangeError)) throw e; }
        }
        if(!submit(packet)) throw Error("Frame rejected");
        canvas.drawImage(surface,(i%2)*512,Math.floor(i/2)*256);
        await device.queue.onSubmittedWorkDone();
      } finally { target.close(); }
    }
  } finally {
    for(const [p,size] of owned) app.blood_free(p,size);
    device.destroy();
  }
}
run().then(()=>window.result="ok",e=>window.result=String(e));
