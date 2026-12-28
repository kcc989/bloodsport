import {meshTarget} from "./mesh.js";

export async function show(job) {
  const {instance:{exports:app}}=await WebAssembly.instantiateStreaming(fetch("reader.wasm"));
  app.__wasm_call_ctors?.();
  const device=await (await navigator.gpu.requestAdapter()).requestDevice();
  const allocations=[];
  const empty=[0,0];
  function allocate(n) {
    const p=app.blood_alloc(n,16)>>>0;
    if(!p) throw Error("Allocation");
    allocations.push([p,n]);
    return [p,n];
  }
  const bytes=([p,n])=>new Uint8Array(app.memory.buffer,p,n);
  async function load(path) {
    const res=await fetch(job.name+"/"+path);
    if(!res.ok) throw Error(path);
    const data=new Uint8Array(await res.arrayBuffer());
    const span=allocate(data.length);
    bytes(span).set(data);
    return span;
  }
  let target;
  try {
    const records=[];
    let count=0,indexCount=0,shared;
    for(const part of job.parts) {
      const input=await Promise.all(["manifest.json","material.json","mesh.bmas","clip.bmas"]
        .map(f=>load(part.node+"/"+f)));
      const info=JSON.parse(new TextDecoder().decode(bytes(input[1])));
      if(shared && (shared.image_sha256!==info.image_sha256 ||
          JSON.stringify(shared.base)!==JSON.stringify(info.base))) throw Error("Batch mismatch");
      shared=info;
      records.push({input,part,v:allocate(part.n*32)[0],idx:allocate(part.count*4)[0]});
      count+=part.n;
      indexCount+=part.count;
    }
    const pixels=allocate(job.width*job.height*4);
    const meta=shared.image_bytes ? await load("texture.json") : empty;
    const blob=shared.image_bytes ? await load("texture.bmas") : empty;
    function publish(data) {
      const [m,s]=records[0].input;
      return app.publish_base(...m,...s,...meta,...data,...pixels);
    }
    if(publish(blob)!==1) throw Error("Texture rejected");
    const vertices=new Float32Array(count*8), indices=new Uint32Array(indexCount);
    function pose(time) {
      let start=0,at=0;
      for(const {input,part,v,idx} of records) {
        if(app.draw_skin(...input.flat(),time,v,part.n*8,idx,part.count)!==1) throw Error("Pose");
        vertices.set(new Float32Array(app.memory.buffer,v,part.n*8),start*8);
        for(const id of new Uint32Array(app.memory.buffer,idx,part.count)) indices[at++]=start+id;
        start+=part.n;
      }
      for(let i=0;i<vertices.length;i+=8) for(let k=0;k<3;k++)
        vertices[i+k]=Math.fround(vertices[i+k]-job.center[k])*job.scale;
    }
    pose(job.times[0]);
    const lit=job.lit ? await import("./lit.js") : null;
    const code=lit ? await lit.litShader() : await (await fetch("mesh.wgsl")).text();
    const canvas=document.querySelector("canvas");
    const material={width:job.width,height:job.height,tint:new Float32Array(shared.base)};
    if(!lit) target=await meshTarget(canvas,device,code,
      {vertices,indices,material,rgba:bytes(pixels)});
    const drawLit=lit && makeLit();
    function makeLit() {
      const n=indices.length*(shared.double_sided?2:1);
      const positions=allocate(vertices.byteLength), ids=allocate(indices.byteLength);
      const camera=allocate(64), rows=allocate(48*n), frames=allocate(64*n), packet=allocate(544);
      const sequential=Uint32Array.from({length:n},(_,i)=>i);
      const identity=new Uint8Array(new Float32Array([1,0,0,0,0,1,0,0,0,0,1,0]).buffer);
      new Float32Array(app.memory.buffer,camera[0],16).set(job.camera);
      return async ()=>{
        bytes(positions).set(new Uint8Array(vertices.buffer));
        bytes(ids).set(new Uint8Array(indices.buffer));
        const [m,s]=records[0].input;
        const length=app.lit_skin(...m,...s,positions[0],vertices.length,ids[0],indices.length,
          camera[0],1,rows[0],12*n,frames[0],16*n,packet[0],1);
        if(length!==208) throw Error("Invalid material packet");
        target?.close();
        target=await lit.litTarget(canvas,device,code,sequential,n,1,n,0,{
          bind:bytes(rows),frames:true,joints:1,morph:new Float32Array(app.memory.buffer,frames[0],16*n),
          shadowSize:1024,cull:"back",filter:"linear",address:"repeat",
          atlas:{...material,rgba:bytes(pixels),format:"rgba8unorm-srgb"},
          normal:{width:1,height:1,rgba:new Uint8Array([128,128,255,255])},
          initialLimit:96<<20,frameLimit:2048
        });
        if(!target.submit(384,384,bytes(packet).subarray(0,length),new Uint8Array(),identity,new Float32Array([0])))
          throw Error("Lit submit rejected");
      };
    }
    async function draw(row) {
      pose(job.times[row]);
      const offset=Math.floor(count/3)*8;
      if(job.samples[row].some((x,i)=>Math.abs(x-vertices[offset+i])>1e-5))
        throw Error("Position, normal or UV mismatch");
      if(lit) await drawLit();
      else {
        target.update(vertices);
        target.submit(384,384,new Float32Array(job.camera));
      }
      await device.queue.onSubmittedWorkDone();
    }
    function reject() {
      if(!shared.image_bytes) return;
      const saved=bytes(pixels).slice();
      bytes(blob)[blob[1]-1]^=1;
      for(const bad of [empty,[blob[0],blob[1]-1],blob]) {
        if(publish(bad)!==0 || !bytes(pixels).every((x,i)=>x===saved[i]))
          throw Error("Changed active texture after failed replacement");
      }
    }
    window.draw=draw;
    window.reject=reject;
    window.closeScene=close;
    await draw(0);
  } catch(error) {close();throw error;}
  function close() {
    target?.close();
    for(const [p,n] of allocations) app.blood_free(p,n);
    device.destroy();
  }
}
