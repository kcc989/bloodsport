// The application supplies a Blood export forwarding to gfx.validate_commands.
// Resource lifetimes and pass ordering are checked there before WebGPU calls.
export function commandDevice(device,format,app,validate,sources) {
  const slots=app.blood_alloc(2048,16)>>>0;
  if (!slots) throw Error("No command table");
  new Uint8Array(app.memory.buffer,slots,2048).fill(0);
  const resources=new Map(), shaders=[...sources];
  let closed=false;
  function drop(id) {
    resources.get(id)?.object.destroy?.();
    resources.delete(id);
  }
  function close() {
    if (closed) return;
    closed=true;
    for (const id of resources.keys()) drop(id);
    app.blood_free(slots,2048);
  }
  function submit(ptr,count,data,length,output) {
    if (closed || ![ptr,count,data,length].every(x=>Number.isInteger(x) && x>=0 && x<=0xffffffff) ||
        count>4096 || ptr%4 || ptr+32*count>app.memory.buffer.byteLength ||
        data+length>app.memory.buffer.byteLength) return false;
    const before=new Uint32Array(app.memory.buffer,ptr,count*8);
    if (!output) for (let i=0;i<count;i++) if (before[i*8]===9) return false;
    if (!validate(slots,64,ptr,count,length,shaders.length)) return false;
    const ops=new Uint32Array(app.memory.buffer,ptr,count*8);
    const bytes=new Uint8Array(app.memory.buffer,data,length);
    let encoder;
    try {
      for (let i=0;i<count-1;i++) {
        const [code,id,a,b,c,d,e]=ops.subarray(i*8,i*8+7);
        const label="gfx "+id;
        let object,binding,pipeline;
        switch (code) {
          case 1:
            object=device.createBuffer({label,size:a,usage:GPUBufferUsage.COPY_DST |
              (b ? GPUBufferUsage.UNIFORM : GPUBufferUsage.STORAGE)});
            binding={buffer:object};
            break;
          case 2:
            object=device.createTexture({label,size:[a,b],format:"rgba8unorm",
              usage:GPUTextureUsage.TEXTURE_BINDING|GPUTextureUsage.COPY_DST});
            device.queue.writeTexture({texture:object},bytes,{offset:c,bytesPerRow:a*4},[a,b]);
            binding=object.createView();
            break;
          case 3: {
            const filter=a ? "linear":"nearest", mode=b ? "repeat":"clamp-to-edge";
            object=binding=device.createSampler({label,magFilter:filter,minFilter:filter,addressModeU:mode,addressModeV:mode});
            break;
          }
          case 4: case 5: {
            const module=device.createShaderModule({label,code:shaders[a]});
            object=code===4 ? device.createComputePipeline({label,layout:"auto",compute:{module,entryPoint:"cs"}}) :
              device.createRenderPipeline({label,layout:"auto",vertex:{module,entryPoint:"vs"},
                fragment:{module,entryPoint:"fs",targets:[{format}]}});
            break;
          }
          case 6:
            pipeline=resources.get(a).object;
            object=device.createBindGroup({label,layout:pipeline.getBindGroupLayout(0),
              entries:[b,c,d,e].filter(Boolean).map((key,binding)=>({binding,resource:resources.get(key).binding}))});
            break;
          case 7:
            device.queue.writeBuffer(resources.get(id).object,a,bytes,b,c);
            continue;
          case 8: case 9: {
            encoder??=device.createCommandEncoder();
            const group=resources.get(id);
            const pass=code===8 ? encoder.beginComputePass() : encoder.beginRenderPass({
              colorAttachments:[{view:output,loadOp:"clear",storeOp:"store",
                clearValue:[24,16,8,0].map(shift=>((c>>>shift)&255)/255)}]});
            pass.setPipeline(group.pipeline);
            pass.setBindGroup(0,group.object);
            if (code===8) pass.dispatchWorkgroups(a,b,c);
            else pass.draw(a,b);
            pass.end();
            continue;
          }
          case 10: drop(id); continue;
          default: throw Error("Unknown command");
        }
        resources.set(id,{object,binding,pipeline});
      }
      if (encoder) device.queue.submit([encoder.finish()]);
      return true;
    } catch (error) {close(); throw error;}
  }
  return {submit,close,get live(){return resources.size;}};
}
