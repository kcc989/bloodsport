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
  for(const [i,canvas] of Array.from(document.querySelectorAll("canvas")).entries()) {
    const vertices = new Float32Array(24*8);
    for(let j=0;j<24;j++) {
      const p = 216*i+9*j;
      vertices.set(gpu.subarray(p,p+6),8*j);
      for(let k=0;k<3;k++) vertices[j*8+k]*=100;
    }
    const target = await meshTarget(canvas,device,shader,{vertices,indices:new Uint32Array(indices),
      material:{width:1,height:1,tint:new Float32Array([1,1,1,1])},rgba:new Uint8Array([76,223,189,255])});
    targets.push(target);
    const camera = new Float32Array([.8,0,-.6,2.1,-.24,.9165,-.32,2.1,-.55,-.4,-.7332,.1,2.75,2,3.666,20]);
    if (!target.submit(340,340,camera)) throw Error("Draw rejected");
  }
  await device.queue.onSubmittedWorkDone();
  const error = await device.popErrorScope();
  if(error) throw error;
  document.querySelector("#stats").textContent=n+" poses · Peak GPU error "+gpuError.toExponential(2);
  window.closeDemo = ()=>{targets.forEach(t=>t.close());device.destroy();};
  return {wasmError,gpuError,n,adapter:adapter.info.architecture};
}
