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
        .map(f=>load(part.folder+"/"+f)));
      const info=JSON.parse(new TextDecoder().decode(bytes(input[1])));
      input.push(info.morph_bytes ? await load(part.folder+"/morph.bmas") : empty);
      const keys=["schema","base","image_sha256","has_uv0","material","metallic","roughness",
                  "emissive","double_sided","maps"];
      if(job.grouped && (!job.lit || info.image_bytes || info.maps.length))
        throw Error("Factor-only material groups required");
      if(!job.grouped && shared && keys.some(k=>JSON.stringify(shared[k])!==JSON.stringify(info[k])))
        throw Error("Batch mismatch");
      shared=info;
      records.push({input,part,info,v:allocate(part.n*32)[0],idx:allocate(part.count*4)[0]});
      count+=part.n;
      indexCount+=part.count;
    }
    const pixels=allocate(job.width*job.height*4);
    const base=job.textures.base??"texture";
    const meta=shared.image_bytes ? await load(base+".json") : empty;
    const blob=shared.image_bytes ? await load(base+".bmas") : empty;
    function publish(data) {
      const [m,s]=records[0].input;
      return app.publish_base(...m,...s,...meta,...data,...pixels);
    }
    if(publish(blob)!==1) throw Error("Texture rejected");
    // Stage each verified dependency before opening the material target.
    const extras=[];
    for(const desc of shared.maps??[]) {
      const index=["base","normal","orm","emissive"].indexOf(desc.slot);
      if(!job.lit || index<1) throw Error("Unsupported channel");
      const stem=job.textures[desc.slot]??desc.slot;
      const header=await load(stem+".json"), data=await load(stem+".bmas");
      const {width,height}=JSON.parse(new TextDecoder().decode(bytes(header)));
      if(!Number.isInteger(width)||!Number.isInteger(height)||width<=0||height<=0||
         width*height>4194304) throw Error("Map budget");
      const dst=allocate(width*height*4);
      const send=span=>app.publish_map(index,...records[0].input[0],...records[0].input[1],
                                      ...header,...span,...dst);
      if(send(data)!==1) throw Error("Rejected "+desc.slot);
      const key=desc.slot==="orm"?"metallicRoughness":desc.slot;
      extras.push({key,width,height,dst,data,send});
    }
    const vertices=new Float32Array(count*8), indices=new Uint32Array(indexCount);
    function pose(time,gain=1) {
      let start=0,at=0;
      for(const {input,part,v,idx} of records) {
        if(app.draw_skin(...input.flat(),time,gain,v,part.n*8,idx,part.count)!==1) throw Error("Pose");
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
      const groups=job.grouped ? records : [records[0]];
      const n=records.reduce((total,r)=>total+r.part.count*(r.info.double_sided?2:1),0);
      function join(slot) {
        const result=allocate(groups.reduce((total,r)=>total+r.input[slot][1],0));
        let at=0;
        for(const r of groups) {
          bytes(result).set(bytes(r.input[slot]),at);
          at+=r.input[slot][1];
        }
        return result;
      }
      const m=join(0), s=join(1), ranges=allocate(groups.length*12);
      new Uint32Array(app.memory.buffer,ranges[0],groups.length*3).set(groups.flatMap(
        r=>[r.input[0][1],r.input[1][1],job.grouped?r.part.count:indices.length]));
      const positions=allocate(vertices.byteLength), ids=allocate(indices.byteLength);
      const camera=allocate(64), rows=allocate(48*n), frames=allocate(64*n), packet=allocate(544);
      const sequential=Uint32Array.from({length:n},(_,i)=>i);
      const identity=new Uint8Array(new Float32Array([1,0,0,0,0,1,0,0,0,0,1,0]).buffer);
      new Float32Array(app.memory.buffer,camera[0],16).set(job.camera);
      return async ()=>{
        bytes(positions).set(new Uint8Array(vertices.buffer));
        bytes(ids).set(new Uint8Array(indices.buffer));
        const length=app.lit_skin(...m,...s,ranges[0],groups.length*3,positions[0],vertices.length,ids[0],indices.length,
          camera[0],1,rows[0],12*n,frames[0],16*n,packet[0],1);
        if(length!==160+48*groups.length) throw Error("Invalid material packet");
        target?.close();
        target=await lit.litTarget(canvas,device,code,sequential,n,1,n,0,{
          bind:bytes(rows),frames:true,joints:1,morph:new Float32Array(app.memory.buffer,frames[0],16*n),
          shadowSize:1024,cull:"back",filter:"linear",address:"repeat",
          atlas:{...material,rgba:bytes(pixels),format:"rgba8unorm-srgb"},
          normal:{width:1,height:1,rgba:new Uint8Array([128,128,255,255])},
          ...Object.fromEntries(extras.map(({key,width,height,dst})=>[key,{width,height,rgba:bytes(dst)}])),
          initialLimit:96<<20,frameLimit:2048
        });
        if(!target.submit(384,384,bytes(packet).subarray(0,length),new Uint8Array(),identity,new Float32Array([0])))
          throw Error("Lit submit rejected");
      };
    }
    async function draw(row,gain=1) {
      pose(job.times[row],gain);
      const offset=Math.floor(count/3)*8;
      if(gain===1 && job.samples[row].some((x,i)=>Math.abs(x-vertices[offset+i])>1e-5))
        throw Error("Position, normal or UV mismatch");
      if(gain===1 && job.reference && vertices.some((x,i)=>!(Math.abs(x-job.reference[row][i])<=1e-5)))
        throw Error("Full pose mismatch");
      if(lit) await drawLit();
      else {
        target.update(vertices);
        target.submit(384,384,new Float32Array(job.camera));
      }
      await device.queue.onSubmittedWorkDone();
    }
    function reject() {
      for(const {input,part,v,idx} of records) {
        const [ptr,size]=input[4];
        if(!size) continue;
        const before=bytes([v,part.n*32]).slice();
        bytes(input[4])[size-1]^=1;
        for(const bad of [empty,[ptr,size-1],input[4]]) {
          if(app.draw_skin(...input.slice(0,4).flat(),...bad,job.times[0],1,v,part.n*8,idx,part.count)!==0 ||
             !bytes([v,part.n*32]).every((x,i)=>x===before[i])) throw Error("Morph rollback");
        }
        bytes(input[4])[size-1]^=1;
      }
      for(const {dst,data,send} of extras) {
        const committed=bytes(dst).slice();
        bytes(data)[data[1]-1]^=1;
        for(const bad of [empty,[data[0],data[1]-1],data]) {
          if(send(bad)!==0 || !bytes(dst).every((x,i)=>x===committed[i]))
            throw Error("Changed active map after failed replacement");
        }
      }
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
