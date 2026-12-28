import {commandDevice} from "./commands.js";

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
  const shader=await (await fetch("frames.wgsl")).text();
  const canvas=document.querySelector("canvas").getContext("2d");
  const owned=[];
  function alloc(n) {
    const p=app.blood_alloc(n,16)>>>0;
    if(!p) throw Error("Allocation failed");
    owned.push([p,n]);
    return p;
  }
  function put(data) {
    const p=alloc(data.length);
    new Uint8Array(app.memory.buffer,p,data.length).set(data);
    return [p,data.length];
  }
  try {
    const doc=JSON.parse(new TextDecoder().decode(await bytes("NormalTangentTest.gltf")));
    const bin=put(await bytes("NormalTangentTest0.bin"));
    const n=23322*12,ops=alloc(12*32),size=n*4+2048*2048*4,data=alloc(size);
    new Uint8Array(app.memory.buffer,data+n*4,size-n*4).set(await bytes("normal.rgba"));
    function plan(scene) {
      const json=put(new TextEncoder().encode(JSON.stringify(scene)));
      return app.frame_plan(...json,...bin,data,n,ops,12);
    }
    for(const [i,name] of ["original","mirrored"].entries()) {
      if(i) {
        doc.extensionsUsed=["KHR_texture_transform"];
        const t={scale:[0,1]};
        doc.materials[0].normalTexture.extensions={KHR_texture_transform:t};
        if(plan(doc)) throw Error("Degenerate transform accepted");
        Object.assign(t,{scale:[-1,1],rotation:.35,offset:[1,0]});
      }
      if(plan(doc)!==23322) throw Error("Tangent generation failed");
      const native=new Float32Array((await bytes(name+".vertices")).buffer);
      const vertices=new Float32Array(app.memory.buffer,data,n);
      let delta=0;
      for(let k=0;k<n;k++) delta=Math.max(delta,Math.abs(native[k]-vertices[k]));
      if(!(delta<1e-5)) throw Error("Geometry mismatch "+delta);
      const gpu=commandDevice(device,"rgba8unorm",app,app.validate_mips,[shader]);
      try {
        const status=await gpu.submitChecked(ops,12,data,size,null);
        if(!status.ok) throw Error(status.message);
        const {rgba}=await gpu.read(1,384*384*4);
        const expected=await bytes(name+".pixels");
        let error=0;
        for(let j=0;j<rgba.length;j++) error=Math.max(error,Math.abs(rgba[j]-expected[j]));
        console.log(name,"browser max vertex delta",delta,"max pixel error",error);
        if(!(error<=2)) throw Error("Render mismatch");
        const pixels=canvas.createImageData(384,384);
        pixels.data.set(rgba);
        canvas.putImageData(pixels,i*384,0);
      } finally {gpu.close();}
    }
  } finally {
    for(const [p,n] of owned) app.blood_free(p,n);
    device.destroy();
  }
}
run().then(()=>window.result="ok",e=>window.result=String(e));
