// Compare every transformed position and normal. No renderer is involved.
export async function comparePalettes(nativeURL) {
  const adapter = await navigator.gpu.requestAdapter();
  if (!adapter) throw Error("WebGPU adapter unavailable");
  const device = await adapter.requestDevice();
  const {instance} = await WebAssembly.instantiateStreaming(fetch("./skin.wasm"));
  const app = instance.exports;
  app.__wasm_call_ctors?.();
  const memory = [];
  const alloc = size => {
    const ptr = app.blood_alloc(size, 16) >>> 0;
    if (!ptr) throw Error("Allocation failed");
    memory.push([ptr, size]);
    return ptr;
  };
  try {
    device.pushErrorScope("validation");
    const pipelines = await compile(device);
    const glb = new Uint8Array(await (await fetch("./coil.glb")).arrayBuffer());
    const n = 10280, m = 61440, joints = 17;
    const src = alloc(glb.length), times = alloc(50*4), bind = alloc(n*64);
    const packed = alloc(50*joints*64), compact = alloc(50*joints*48), counts = alloc(24);
    const cpu = alloc(50*n*32), indices = alloc(m*4), checksum = alloc(4);
    new Uint8Array(app.memory.buffer,src,glb.length).set(glb);
    const native = nativeURL && new Float32Array(await (await fetch(nativeURL)).arrayBuffer());
    if (native && native.length !== 61*n*8) throw Error("Unexpected native vertex count");
    let offset = 0;
    const results = [];
    for (const [count,start] of [[1,0],[10,2.75],[50,0.375]]) {
      const at = new Float32Array(app.memory.buffer,times,count);
      for (let i = 0; i < count; i++) at[i] = start + i/32;
      if (!app.skin_extract(src,glb.length,times,count,bind,n,packed,count*joints,counts,6))
        throw Error("Palette export rejected");
      if (!app.skin_compact(packed,count*joints,compact,count*joints)) throw Error("Compact conversion rejected");
      if (!app.skin_batch(src,glb.length,start,1,count,cpu,n*count,indices,m,checksum,1))
        throw Error("CPU reference rejected");
      // Reacquire views after WASM calls which may grow memory.
      const buffer = app.memory.buffer;
      const meta = new Uint32Array(buffer,counts,5);
      if (meta.join() !== [n,m,17,18,18].join() || new Float32Array(buffer,counts+20,1)[0] !== 4)
        throw Error("Unexpected skin metadata");
      const expected = new Float32Array(buffer,cpu,n*count*8);
      results.push(...await checkRecords(device,pipelines,
        {buffer,bind,packed,compact,n,joints,count,expected,native,offset}));
      offset += expected.length;
    }
    const error = await device.popErrorScope();
    if (error) throw Error(error.message);
    return {adapter:adapter.info.architecture,results};
  } finally {
    for (const [ptr,size] of memory) app.blood_free(ptr,size);
    device.destroy();
  }
}

async function compile(device) {
  const code = await (await fetch("./parity.wgsl")).text();
  const module = device.createShaderModule({code});
  return await Promise.all(["compare","compareRows"].map(entryPoint => device.createComputePipelineAsync({
    layout:"auto", compute:{module,entryPoint}
  })));
}

async function checkRecords(device,pipelines,
    {buffer,bind,packed,compact,n,joints,count,expected,native,offset}) {
  const results = [];
  const input = (ptr,size) => {
    const b = device.createBuffer({size,usage:GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST});
    device.queue.writeBuffer(b,0,new Uint8Array(buffer,ptr,size));
    return b;
  };
  for (const [mode,pipeline] of pipelines.entries()) {
    const stride = mode ? 48 : 64;
    const size = expected.byteLength;
    const out = device.createBuffer({size,usage:GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_SRC});
    const read = device.createBuffer({size,usage:GPUBufferUsage.MAP_READ|GPUBufferUsage.COPY_DST});
    const resources = [input(bind,n*64),input(mode ? compact : packed,count*joints*stride),out];
    const group = device.createBindGroup({layout:pipeline.getBindGroupLayout(0),
      entries:resources.map((buffer,binding)=>({binding:mode && binding===1 ? 3 : binding,resource:{buffer}}))});
    const encoder = device.createCommandEncoder();
    const pass = encoder.beginComputePass();
    pass.setPipeline(pipeline);
    pass.setBindGroup(0,group);
    pass.dispatchWorkgroups(Math.ceil(n/64),count);
    pass.end();
    encoder.copyBufferToBuffer(out,0,read,0,size);
    device.queue.submit([encoder.finish()]);
    await read.mapAsync(GPUMapMode.READ);
    const actual = new Float32Array(read.getMappedRange());
    let position = 0, normal = 0, nativeMax = 0;
    for (let i=0; i<expected.length; i+=8) {
      if (!(Math.abs(actual[i+3]-1) <= 1e-6) || actual[i+7] !== 0) throw Error("Invalid affine lanes");
      for (let k=0; k<3; k++) {
        if (native) nativeMax = Math.max(nativeMax,
          Math.abs(native[offset+i+k]-actual[i+k]),
          Math.abs(native[offset+i+3+k]-actual[i+4+k]));
        position = Math.max(position,Math.abs(expected[i+k]-actual[i+k]));
        normal = Math.max(normal,Math.abs(expected[i+3+k]-actual[i+4+k]));
      }
    }
    read.unmap();
    for (const b of [...resources,read]) b.destroy();
    if (!(position <= 1e-5 && normal <= 1e-5 && nativeMax <= 1e-5)) throw Error("Palette mismatch: "+position+", "+normal);
    results.push({stride,count,vertices:n*count,position,normal,nativeMax:native ? nativeMax : null});
  }
  return results;
}

// Test-only native record files emitted by examples/assets/rigs.
export async function compareRecords(names) {
  const adapter = await navigator.gpu.requestAdapter();
  if (!adapter) throw Error("WebGPU adapter unavailable");
  const device = await adapter.requestDevice();
  try {
    device.pushErrorScope("validation");
    const pipelines = await compile(device);
    const results = {};
    for (const name of names) {
      const buffer = await (await fetch(name+".bin")).arrayBuffer();
      const [n,joints,count] = new Uint32Array(buffer,0,3);
      const bind = 12, packed = bind+n*64, compact = packed+joints*count*64;
      const start = compact+joints*count*48;
      if (!n || !joints || !count || start+n*count*32 !== buffer.byteLength)
        throw Error("Invalid test records");
      const expected = new Float32Array(buffer,start,n*count*8);
      try {
        results[name] = await checkRecords(device,pipelines,
          {buffer,bind,packed,compact,n,joints,count,expected});
      } catch (e) { throw Error(name+": "+e.message); }
    }
    const error = await device.popErrorScope();
    if (error) throw Error(error.message);
    return {adapter:adapter.info.architecture,results};
  } finally { device.destroy(); }
}
