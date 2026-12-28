// A context borrows a device. No canvas, event loop, implicit submit or globals.
// Callers own mesh, material and depth target leases. One in-flight set of
// draw records per context. Submit before changing that set or its resources.
export async function drawList(device, code, format, capacity) {
  if (!Number.isInteger(capacity) || capacity < 1 || capacity*64 > device.limits.maxStorageBufferBindingSize)
    throw RangeError("Invalid draw capacity");
  const module = device.createShaderModule({code});
  const pipelines = await Promise.all(["triangle-list","line-list"].map((topology,i) =>
    device.createRenderPipelineAsync({
      layout:"auto", primitive:{topology},
      vertex:{module, entryPoint:"project", buffers:[{arrayStride:12,
        attributes:[{shaderLocation:0,offset:0,format:"float32x3"}]}]},
      fragment:{module, entryPoint:i ? "ink" : "shade", targets:[{format}]},
      depthStencil:{format:"depth32float",depthWriteEnabled:!i,depthCompare:i ? "less-equal" : "less"},
    })));
  const buffer = (size,usage) => device.createBuffer({size,usage:usage|GPUBufferUsage.COPY_DST});
  const view = buffer(96,GPUBufferUsage.UNIFORM);
  const records = buffer(64*capacity,GPUBufferUsage.STORAGE);
  const live = new Map();
  let closed = false;
  function check(ok) {
    if (closed) throw Error("Closed draw context");
    if (!ok) throw RangeError("Invalid draw resource or range");
  }
  function own(entry, methods = {}) {
    const key = Object.freeze({...methods, close() {
      if (live.delete(key)) entry.destroy();
    }});
    live.set(key,entry);
    return key;
  }
  function lookup(key,kind) {
    const item = live.get(key);
    check(item && item.kind === kind);
    return item;
  }
  function geometry(xyz, indices, maxVertices) {
    const lines = indices == null;
    check(xyz instanceof Float32Array && xyz.length%3===0 && xyz.every(Number.isFinite) &&
          Number.isInteger(maxVertices) && maxVertices>=1 && maxVertices*12<=device.limits.maxBufferSize &&
          xyz.length<=maxVertices*3);
    if (lines) check(xyz.length%6===0);
    else check(indices instanceof Uint32Array && indices.length>0 && indices.length%3===0 &&
               indices.byteLength<=device.limits.maxBufferSize && indices.every(i=>i<xyz.length/3));
    const vertices = buffer(12*maxVertices,GPUBufferUsage.VERTEX);
    const index = lines ? null : buffer(indices.byteLength,GPUBufferUsage.INDEX);
    if (index) device.queue.writeBuffer(index,0,indices);
    if (xyz.length) device.queue.writeBuffer(vertices,0,xyz);
    const entry = {kind:"mesh",vertices,index,lines,count:lines ? xyz.length/3 : indices.length,
      destroy() {vertices.destroy(); index?.destroy();}};
    const handle = own(entry,{update(data) {
      check(live.has(handle) && data instanceof Float32Array && data.every(Number.isFinite) &&
        (lines ? data.length%6===0 && data.length<=3*maxVertices : data.length===3*maxVertices));
      if (data.length) device.queue.writeBuffer(vertices,0,data);
      if (lines) entry.count = data.length/3;
    }});
    return handle;
  }
  return {
    mesh(xyz,indices) {
      check(indices instanceof Uint32Array);
      return geometry(xyz,indices,xyz.length/3);
    },
    lines(maxVertices) {return geometry(new Float32Array(0),null,maxVertices);},
    material(color) {
      check(color instanceof Float32Array && color.length===4 && color.every(Number.isFinite));
      const paint = buffer(16,GPUBufferUsage.UNIFORM);
      device.queue.writeBuffer(paint,0,color);
      const groups = pipelines.map(p=>device.createBindGroup({layout:p.getBindGroupLayout(0),
        entries:[view,records,paint].map((buffer,binding)=>({binding,resource:{buffer}}))}));
      const handle = own({kind:"material",groups,destroy(){paint.destroy();}}, {update(next) {
        check(live.has(handle) && next instanceof Float32Array && next.length===4 && next.every(Number.isFinite));
        device.queue.writeBuffer(paint,0,next);
      }});
      return handle;
    },
    target() {
      check(true);
      const entry = {kind:"target",destroy(){entry.depth?.destroy();}};
      const handle = own(entry,{resize(w,h) {
        check(live.has(handle) && [w,h].every(n=>Number.isInteger(n) && n>=0 && n<=device.limits.maxTextureDimension2D));
        if (!w || !h) return false;
        if (entry.depth?.width===w && entry.depth.height===h) return true;
        const depth = device.createTexture({size:[w,h],format:"depth32float",usage:GPUTextureUsage.RENDER_ATTACHMENT});
        const attachment = depth.createView();
        entry.destroy();
        Object.assign(entry,{depth,attachment});
        return true;
      }});
      return handle;
    },
    encode(encoder,target,color,pass,draws,meshes,materials) {
      const {attachment} = lookup(target,"target");
      check(attachment && color && pass instanceof Float32Array && pass.length===24 && pass.every(Number.isFinite) &&
        pass[11]>0 && pass[15]>pass[11] && Math.hypot(...pass.subarray(20,23))>0 &&
        draws instanceof Uint32Array && draws.length%16===0 && draws.length<=16*capacity);
      const floats = new Float32Array(draws.buffer,draws.byteOffset,draws.length);
      for (let i=0; i<draws.length; i+=16) {
        const m = lookup(meshes[draws[i]],"mesh");
        lookup(materials[draws[i+1]],"material");
        const step = m.lines ? 2 : 3;
        check(draws[i+2]%step===0 && draws[i+3]>0 && draws[i+3]%step===0 &&
              draws[i+2]+draws[i+3]<=m.count && floats.subarray(i+4,i+16).every(Number.isFinite));
      }
      device.queue.writeBuffer(view,0,pass);
      if (draws.length) device.queue.writeBuffer(records,0,draws);
      const rp = encoder.beginRenderPass({
        colorAttachments:[{view:color,loadOp:"clear",storeOp:"store",clearValue:pass.subarray(16,20)}],
        depthStencilAttachment:{view:attachment,depthLoadOp:"clear",depthClearValue:1,depthStoreOp:"discard"},
      });
      for (let i=0; i<draws.length; i+=16) {
        const m = live.get(meshes[draws[i]]), mat = live.get(materials[draws[i+1]]);
        const kind = Number(m.lines);
        rp.setPipeline(pipelines[kind]);
        rp.setBindGroup(0,mat.groups[kind]);
        rp.setVertexBuffer(0,m.vertices);
        if (m.lines) rp.draw(draws[i+3],1,draws[i+2],i/16);
        else {
          rp.setIndexBuffer(m.index,"uint32");
          rp.drawIndexed(draws[i+3],1,draws[i+2],0,i/16);
        }
      }
      rp.end();
    },
    close() {
      if (closed) return;
      for (const key of live.keys()) key.close();
      view.destroy();
      records.destroy();
      closed = true;
    },
  };
}
