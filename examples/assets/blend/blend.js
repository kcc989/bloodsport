import {commandDevice} from "./commands.js";

async function bytes(name) {
  const response=await fetch(name);
  if(!response.ok) throw Error("Missing "+name);
  return new Uint8Array(await response.arrayBuffer());
}

async function run() {
  const {instance}=await WebAssembly.instantiateStreaming(fetch("reader.wasm"));
  const app=instance.exports;
  app.__wasm_call_ctors?.();
  const adapter=await navigator.gpu.requestAdapter();
  const device=await adapter.requestDevice();
  const canvas=document.querySelector("canvas").getContext("2d");
  const owned=[];
  function put(data) {
    const p=app.blood_alloc(data.length,16)>>>0;
    if(!p) throw Error("Allocation failed");
    owned.push([p,data.length]);
    new Uint8Array(app.memory.buffer,p,data.length).set(data);
    return [p,data.length];
  }
  try {
    const common=new TextDecoder().decode(await bytes("card.wgsl"));
    const shaders=await Promise.all(["solid","over"].map(async name=>
      common+new TextDecoder().decode(await bytes(name+".wgsl"))));
    const json=put(await bytes("cards.json")),bin=put(await bytes("CompareAlphaCoverage.bin"));
    const tex=await bytes("cards.rgba");
    const [ops]=put(new Uint8Array(26*32)),[data,size]=put(new Uint8Array(256+tex.length));
    new Uint8Array(app.memory.buffer,data+256,tex.length).set(tex);
    for(let i=0;i<4;i++) {
      const prepare=ids=>{
        const [order]=put(new Uint8Array(new Uint32Array(ids).buffer));
        return app.blend_plan(...json,...bin,order,ids.length,i>>1,Number(document.body.dataset.lit),data,64,ops,26);
      };
      if(prepare([2,2])||prepare([0,3])) throw Error("Invalid order accepted");
      if(prepare(i%2?[3,2]:[2,3])!==26) throw Error("Plan failed");
      const gpu=commandDevice(device,"rgba8unorm",app,app.validate_mips,shaders);
      try {
        const status=await gpu.submitChecked(ops,26,data,size,null);
        if(!status.ok) throw Error(status.message);
        const {rgba}=await gpu.read(1,256*256*4);
        for(const ext of ["native","expected"]) {
          const ref=await bytes(i+"."+ext);
          if(ref.length!==rgba.length) throw Error("Readback length");
          let diff=0;
          for(let j=0;j<rgba.length;j++) diff=Math.max(diff,Math.abs(rgba[j]-ref[j]));
          console.log("blend",i,ext,"max RGBA error",diff);
          if(diff>(ext==="native"?2:3)) throw Error("Color mismatch");
        }
        // Composite the premultiplied linear target over a checker for display.
        const image=canvas.createImageData(256,256);
        for(let j=0;j<rgba.length;j+=4) {
          const bg=(((j>>6)^(j>>14))&1) ? .17 : .32;
          for(let c=0;c<3;c++) {
            const x=rgba[j+c]/255+bg*(1-rgba[j+3]/255);
            image.data[j+c]=255*(x<=.0031308?12.92*x:1.055*x**(1/2.4)-.055);
          }
          image.data[j+3]=255;
        }
        canvas.putImageData(image,256*(i%2),256*(i>>1));
      } finally { gpu.close(); }
    }
  } finally {
    for(const [p,n] of owned) app.blood_free(p,n);
    device.destroy();
  }
}
run().then(()=>window.result="ok",e=>window.result=String(e));
