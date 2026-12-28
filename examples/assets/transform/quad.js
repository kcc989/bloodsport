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
  const shader=await (await fetch("quad.wgsl")).text();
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
    const doc=await bytes("TextureTransformTest.gltf");
    const json=put(doc),bin=put(await bytes("TextureTransformTest.bin"));
    const ops=alloc(11*32),data=alloc(96+1024*1024*4);
    const cube=put(await bytes("MultiUVTest.glb")),range=alloc(8);
    for(let i=0;i<8;i++) {
      const image=i<3?"UV":"Arrow";
      const png=i<6?put(await bytes(image+".png")):null;
      const rgba=await bytes((i<6?image:i)+".rgba");
      if(i===0) {
        const invalid=JSON.parse(new TextDecoder().decode(doc));
        invalid.materials[0].pbrMetallicRoughness.baseColorTexture.extensions.KHR_texture_transform.scale=[1];
        const bad=put(new TextEncoder().encode(JSON.stringify(invalid)));
        if(app.quad_plan(...bad,...bin,...png,i,data,24,ops,11)) throw Error("Invalid scale accepted");
      }
      const width=i<6?app.quad_plan(...json,...bin,...png,i,data,24,ops,11)
        :app.multi_plan(...cube,i-6,data,24,range,2,ops,11);
      if(i>=6) {
        const [start,length]=new Uint32Array(app.memory.buffer,range,2);
        if(i===6?(start!==0||length!==15150):(start!==15150||length!==24001))
          throw Error("Unexpected image binding");
      }
      if(!width||width*width*4!==rgba.length) throw Error("Import failed");
      const native=new Float32Array((await bytes(i+".vertices")).buffer);
      const vertices=new Float32Array(app.memory.buffer,data,24);
      if(vertices.some((v,j)=>!(Math.abs(v-native[j])<2e-6))) throw Error("Geometry mismatch");
      new Uint8Array(app.memory.buffer,data+96,rgba.length).set(rgba);
      const gpu=commandDevice(device,"rgba8unorm",app,app.validate_mips,[shader]);
      try {
        const status=await gpu.submitChecked(ops,11,data,96+rgba.length,null);
        if(!status.ok) throw Error(status.message);
        const {rgba:out}=await gpu.read(1,65536);
        for(const ext of ["pixels","expected"]) {
          const expected=await bytes(i+"."+ext);
          let error=0;
          for(let j=0;j<out.length;j++) error=Math.max(error,Math.abs(out[j]-expected[j]));
          if(error>2) throw Error("Image mismatch "+i+" "+ext+" "+error);
          console.log("Quad",i,"browser max byte error vs",ext,error);
        }
        // Convert the linear render target for display after the comparisons.
        const pixels=canvas.createImageData(128,128);
        pixels.data.set(out);
        for(let j=0;j<out.length;j++) if(j%4!==3) {
          const x=out[j]/255;
          pixels.data[j]=255*(x<=.0031308?12.92*x:1.055*x**(1/2.4)-.055);
        }
        if(i<6) canvas.putImageData(pixels,(i%3)*132,Math.floor(i/3)*132);
      } finally {gpu.close();}
    }
  } finally {
    for(const [p,n] of owned) app.blood_free(p,n);
    device.destroy();
  }
}
run().then(()=>window.result="ok",e=>window.result=String(e));
