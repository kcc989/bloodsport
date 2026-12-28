import {meshTarget} from "./mesh.js";

export async function check() {
  const {samples,reference,streams,indices} = await (await fetch("case.json")).json();
  const {instance} = await WebAssembly.instantiateStreaming(fetch("view.wasm"));
  const app = instance.exports;
  app.__wasm_call_ctors?.();
  let wasmError = 0, gpuError = 0;
  const weights = [];
  for (const [mode,name] of ["AnimatedMorphCube","bound"].entries()) {
    const bytes = new Uint8Array(await (await fetch(name+".glb")).arrayBuffer());
    const src = app.blood_alloc(bytes.length,16), out = app.blood_alloc(872,16);
    if (!src || !out) throw Error("Allocation failed");
    try {
      new Uint8Array(app.memory.buffer,src,bytes.length).set(bytes);
      for (const [i,t] of samples.entries()) {
        if (app.deform(src,bytes.length,mode,t,out,218)!==24) throw Error("GLB rejected");
        const row = new Float32Array(app.memory.buffer,out,218);
        weights.push(row[0],row[1]);
        row.forEach((v,j)=>{wasmError = Math.max(wasmError,Math.abs(v-reference[(mode*samples.length+i)*218+j]));});
      }
    } finally {
      app.blood_free(src,bytes.length);
      app.blood_free(out,872);
    }
  }
  const adapter = await navigator.gpu.requestAdapter();
  const device = await adapter.requestDevice();
  device.pushErrorScope("validation");
  const code = await (await fetch("morph.wgsl")).text();
  const pipeline = await device.createComputePipelineAsync({layout:"auto",
    compute:{module:device.createShaderModule({code}),entryPoint:"main"}});
  const n = samples.length*2, size = n*216*4;
  const U = GPUBufferUsage;
  const buffers = [streams,weights].map(data=>{
    const b = device.createBuffer({size:data.length*4,usage:U.STORAGE|U.COPY_DST});
    device.queue.writeBuffer(b,0,new Float32Array(data));
    return b;
  });
  buffers.push(device.createBuffer({size,usage:U.STORAGE|U.COPY_SRC}));
  const read = device.createBuffer({size,usage:U.MAP_READ|U.COPY_DST});
  const encoder = device.createCommandEncoder();
  const pass = encoder.beginComputePass();
  pass.setPipeline(pipeline);
  pass.setBindGroup(0,device.createBindGroup({layout:pipeline.getBindGroupLayout(0),
    entries:buffers.map((buffer,binding)=>({binding,resource:{buffer}}))}));
  pass.dispatchWorkgroups(1,n);
  pass.end();
  encoder.copyBufferToBuffer(buffers[2],0,read,0,size);
  device.queue.submit([encoder.finish()]);
  await read.mapAsync(GPUMapMode.READ);
  const gpu = new Float32Array(read.getMappedRange()).slice();
  read.unmap();
  for(const b of [...buffers,read]) b.destroy();
  gpu.forEach((v,k)=>{
    const offset = Math.floor(k/216)*218+2+k%216;
    gpuError = Math.max(gpuError,Math.abs(v-reference[offset]));
  });
  const shader = await (await fetch("mesh.wgsl")).text();
  const targets = [];
  const motion = [await restoreMotion(app,samples,0),await restoreMotion(app,samples,1)];
  for(const [i,canvas] of Array.from(document.querySelectorAll("canvas")).entries()) {
    const vertices = new Float32Array(24*8);
    const triangles = new Uint32Array(indices);
    if(i<3) {
      for(let j=0;j<24;j++) {
        const p = 216*i+9*j;
        vertices.set(gpu.subarray(p,p+6),8*j);
      }
    } else {
      const bytes = new Uint8Array(await (await fetch((i-3)+".bmas")).arrayBuffer());
      const src = app.blood_alloc(bytes.length,16);
      const v = app.blood_alloc(vertices.byteLength,16), ix = app.blood_alloc(triangles.byteLength,16);
      if(!src || !v || !ix) throw Error("Snapshot allocation failed");
      try {
        new Uint8Array(app.memory.buffer,src,bytes.length).set(bytes);
        if(!app.restore(src,bytes.length,v,vertices.length,ix,triangles.length)) throw Error("Restore failed");
        vertices.set(new Float32Array(app.memory.buffer,v,vertices.length));
        triangles.set(new Uint32Array(app.memory.buffer,ix,triangles.length));
        if(!triangles.every((x,k)=>x===indices[k])) throw Error("Topology mismatch");
        for(let j=0;j<24;j++) {
          const start = (samples.length+i-3)*218+2+j*9;
          for(let k=0;k<3;k++) if(Math.abs(vertices[8*j+k]-reference[start+k])>1e-6)
            throw Error("Skinned position mismatch");
        }
      } finally {
        app.blood_free(src,bytes.length);
        app.blood_free(v,vertices.byteLength);
        app.blood_free(ix,triangles.byteLength);
      }
    }
    if(i>=3) {
      // Check independently cooked static snapshots, then draw the animated decode.
      const frames = motion[1].frames;
      for(let j=0;j<24;j++) for(let k=0;k<6;k++) {
        const v = frames[(i-3)*144+6*j+k];
        if(Math.abs(v-vertices[8*j+k])>1e-5) throw Error("Snapshot and motion differ");
        vertices[8*j+k] = v;
      }
    }
    for(let j=0;j<24;j++) for(let k=0;k<3;k++) vertices[j*8+k]*=100;
    const target = await meshTarget(canvas,device,shader,{vertices,indices:triangles,
      material:{width:1,height:1,tint:new Float32Array([1,1,1,1])},rgba:new Uint8Array(i<3?[76,223,189,255]:[255,174,92,255])});
    targets.push(target);
    const camera = new Float32Array([.8,0,-.6,2.1,-.24,.9165,-.32,2.1,-.55,-.4,-.7332,.1,2.75,2,3.666,20]);
    if (!target.submit(340,340,camera)) throw Error("Draw rejected");
  }
  await device.queue.onSubmittedWorkDone();
  const error = await device.popErrorScope();
  if(error) throw error;
  document.querySelector("#stats").textContent=n+" poses · Peak GPU error "+gpuError.toExponential(2);
  window.closeDemo = ()=>{targets.forEach(t=>t.close());device.destroy();};
  return {motion:motion.map(m=>m.stats),prepared:await comparePrepared(app,samples),wasmError,gpuError,n,adapter:adapter.info.architecture};
}

async function comparePrepared(app,samples) {
  const read = async name=>new Uint8Array(await (await fetch(name)).arrayBuffer());
  const expected = new Float32Array((await read("expected.bin")).buffer);
  const base = await read("base.bin"), patch = await read("patch.bin");
  const joined = new Uint8Array(base.length+patch.length);
  joined.set(base);joined.set(patch,base.length);
  const results = [];
  for(const path of ["bound.glb","sparse.glb","split.gltf"]) {
    const owned = [];
    const alloc = bytes=>{
      const p = app.blood_alloc(bytes.byteLength,16)>>>0;
      if(!p) throw Error("Allocation failed");
      owned.push([p,bytes.byteLength]);
      new Uint8Array(app.memory.buffer,p,bytes.byteLength).set(new Uint8Array(bytes.buffer));
      return p;
    };
    try {
      const data = await read(path), split = path==="split.gltf";
      const input = alloc(data), bin = split?alloc(joined):input;
      const times = alloc(new Float32Array(samples)), out = alloc(new Float32Array(expected.length));
      const costs = [];
      for(let i=0;i<11;i++) {
        const start = performance.now();
        for(let j=0;j<25;j++) if(!app.prepared(input,data.length,bin,split?joined.length:0,BigInt(split?base.length:0),65536n,
            times,samples.length,out,expected.length)) throw Error("Preparation rejected "+path);
        costs.push((performance.now()-start)*1000/25);
      }
      const values = new Float32Array(app.memory.buffer,out,expected.length);
      const error = values.reduce((m,x,i)=>Math.max(m,Math.abs(x-expected[i])),0);
      if(!(error<2e-6)) throw Error("Prepared pose mismatch "+path);
      results.push({path,error,medianUs:costs.sort((a,b)=>a-b)[5]});
    } finally {
      for(const [p,n] of owned) app.blood_free(p,n);
    }
  }
  return results;
}

async function restoreMotion(app,samples,mode) {
  const owned = [];
  function alloc(bytes) {
    const ptr = app.blood_alloc(bytes.byteLength,16)>>>0;
    if(!ptr) throw Error("Cache allocation failed");
    owned.push([ptr,bytes.byteLength]);
    new Uint8Array(app.memory.buffer,ptr,bytes.byteLength).set(new Uint8Array(bytes.buffer));
    return [ptr,bytes.byteLength];
  }
  try {
    const read = async key=>new Uint8Array(await (await fetch(mode+"."+key)).arrayBuffer());
    const mesh = alloc(await read("mesh")), clip = mode?alloc(await read("clip")):[mesh[0],0];
    const record = alloc(await read("morph")), times = alloc(new Float32Array(samples));
    const expected = new Float32Array((await read("frames")).buffer);
    const [out] = alloc(new Float32Array(expected.length));
    const run = ()=>app.frames(...mesh,...clip,...record,times[0],samples.length,out,expected.length);
    const costs = [];
    for(let i=0;i<11;i++) {
      const start = performance.now();
      for(let j=0;j<25;j++) if(!run()) throw Error("Motion restore rejected");
      costs.push((performance.now()-start)*1000/25);
    }
    const frames = new Float32Array(app.memory.buffer,out,expected.length).slice();
    const error = frames.reduce((m,v,k)=>Math.max(m,Math.abs(v-expected[k])),0);
    if(!(error<1e-5)) throw Error("Native and WASM motion differ");
    new Uint8Array(app.memory.buffer,record[0],record[1])[64] ^= 1;
    if(run()) throw Error("Corrupt motion accepted");
    return {frames,stats:{mode,error,medianUs:costs.sort((a,b)=>a-b)[5]}};
  } finally {
    for(const [p,n] of owned) app.blood_free(p,n);
  }
}
