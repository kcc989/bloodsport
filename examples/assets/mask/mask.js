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
      const expected=await bytes(i+".frame"),packet=new Uint8Array(app.memory.buffer,ptr,n).slice();
      if(n!==608||packet.some((v,k)=>v!==expected[k])) throw Error("Cutout packet mismatch");
      const surface=document.createElement("canvas");
      const width=i===5?128:1024;
      const options={
        bind,morph,joints:1,frames:true,cutouts:true,shadowSize:1024,
        normal:{width:1,height:1,rgba:new Uint8Array([255,255,255,255])},
        atlas:{width,height:width,rgba:await bytes(width+".rgba"),format:"rgba8unorm-srgb"},
        initialLimit:16<<20,frameLimit:2048
      };
      const open=spotShadow=>litTarget(surface,device,code,indices,8,1,12,0,{...options,spotShadow});
      let target=await open(false);
      const submit=data=>target.submit(512,256,data,new Uint8Array(),palette,new Float32Array([0]));
      function reject(data) {
        try { submit(data); throw Error("Malformed frame accepted"); }
        catch(e) { if(!(e instanceof RangeError)) throw e; }
      }
      const moving=i===0||i===5;
      const sequence=[];
      try {
        const invalid=packet.slice();
        new DataView(invalid.buffer).setFloat32(576,NaN,true);
        reject(invalid);
        reject(packet.slice(0,604));
        if(moving) {
          const expected=await bytes(i+".spots");
          const [dst]=put(new Uint8Array(1440));
          for(let step=0;step<3;step++) {
            if(app.mask_spot(ptr,1,step,dst,1)!==1440) throw Error("Spot frame rejected");
            const row=new Uint8Array(app.memory.buffer,dst,1440).slice();
            if(row.some((v,k)=>v!==expected[step*1440+k])) throw Error("Spot packet mismatch");
            sequence.push(row);
          }
          reject(sequence[0]);
        }
        if(!submit(packet)) throw Error("Frame rejected");
        canvas.drawImage(surface,(i%2)*512,Math.floor(i/2)*256);
        await device.queue.onSubmittedWorkDone();
      } finally { target.close(); }
      if(!moving) continue;
      // Rebuild with two tiles on the same device and canvas. Reuse the
      // dual target across the light sweep, rewind and directional return.
      target=await open(true);
      try {
        const invalid=sequence[0].slice();
        new DataView(invalid.buffer).setFloat32(1408,-1,true);
        reject(invalid);
        reject(sequence[0].slice(0,1376));
        for(let step=0;step<5;step++) {
          if(!submit(step===4?packet:sequence[step%3])) throw Error("Spot submit failed");
          const index=step===4 ? i : (i===0?6:9)+step%3;
          const x=index%2*512,y=Math.floor(index/2)*256;
          const before=step>=3?canvas.getImageData(x,y,512,256).data:null;
          canvas.drawImage(surface,x,y);
          if(before && canvas.getImageData(x,y,512,256).data.some((v,k)=>v!==before[k]))
            throw Error("Replay mismatch");
          await device.queue.onSubmittedWorkDone();
        }
      } finally { target.close(); }
    }
  } finally {
    for(const [p,size] of owned) app.blood_free(p,size);
    device.destroy();
  }
}
run().then(()=>window.result="ok",e=>window.result=String(e));
