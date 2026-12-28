import {readRGBA8} from "./readback.js";
// The application supplies a Blood export forwarding to gfx.validate_commands.
// Resource lifetimes and pass ordering are checked there before WebGPU calls.
export function commandDevice(device,format,app,validate,sources,stream=false) {
  const slots=app.blood_alloc(2048,16)>>>0;
  if (!slots) throw Error("No command table");
  new Uint8Array(app.memory.buffer,slots,2048).fill(0);
  const resources=new Map(), shaders=[...sources];
  let closed=false,reading=false;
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
  function submit(ptr,count,data,length,output,width=0,height=0) {
    if (closed || ![ptr,count,data,length].every(x=>Number.isInteger(x) && x>=0 && x<=0xffffffff) ||
        count>4096 || ptr%4 || ptr+32*count>app.memory.buffer.byteLength ||
        data+length>app.memory.buffer.byteLength) return false;
    const before=new Uint32Array(app.memory.buffer,ptr,count*8);
    if (!output) for (let i=0;i<count;i++) if ([9,12].includes(before[i*8])) return false;
    if (count && (before[count*8-6] || before[count*8-5]) &&
        (before[count*8-6]!==width || before[count*8-5]!==height)) return false;
    if (!(stream ? validate(slots,64,ptr,count,data,length,shaders.length) : validate(slots,64,ptr,count,length,shaders.length))) return false;
    const ops=new Uint32Array(app.memory.buffer,ptr,count*8);
    const bytes=new Uint8Array(app.memory.buffer,data,length);
    let encoder;
    try {
      for (let i=0;i<count-1;i++) {
        const [code,id,a,b,c,d,e,f]=ops.subarray(i*8,i*8+8);
        const label="gfx "+id;
        let object,binding,pipeline;
        switch (code) {
          case 1:
            object=device.createBuffer({label,size:a,usage:GPUBufferUsage.COPY_DST |
              [GPUBufferUsage.STORAGE,GPUBufferUsage.UNIFORM,GPUBufferUsage.VERTEX,GPUBufferUsage.INDEX][b]});
            binding={buffer:object};
            break;
          case 2:
            object=device.createTexture({label,size:[a,b],format:d===2?"depth32float":"rgba8unorm",
              usage:d===2 ? GPUTextureUsage.RENDER_ATTACHMENT : GPUTextureUsage.TEXTURE_BINDING |
                (d===1 ? GPUTextureUsage.STORAGE_BINDING|GPUTextureUsage.COPY_SRC : GPUTextureUsage.COPY_DST)});
            if (!d) device.queue.writeTexture({texture:object},bytes,{offset:c,bytesPerRow:a*4},[a,b]);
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
              device.createRenderPipeline({label,layout:"auto",
                vertex:{module,entryPoint:"vs",buffers:b?[{arrayStride:b,attributes:[c,d].filter(Boolean).map(
                  (lanes,i)=>({format:lanes===1?"float32":"float32x"+lanes,offset:i*c*4,shaderLocation:i}))}]:[]},
                primitive:{cullMode:e&2?"back":"none"},
                depthStencil:e&1?{format:"depth32float",depthWriteEnabled:true,depthCompare:"less"}:undefined,
                fragment:{module,entryPoint:"fs",targets:[{format,blend:e&4?{
                  color:{srcFactor:"src-alpha",dstFactor:"one-minus-src-alpha"},
                  alpha:{srcFactor:"one",dstFactor:"one-minus-src-alpha"}}:undefined}]}});
            break;
          }
          case 6:
            pipeline=resources.get(a).object;
            object=device.createBindGroup({label,layout:pipeline.getBindGroupLayout(f),
              entries:[b,c,d,e].filter(Boolean).map((key,binding)=>({binding,resource:resources.get(key).binding}))});
            break;
          case 7:
            device.queue.writeBuffer(resources.get(id).object,a,bytes,b,c);
            continue;
          case 8: case 9: case 12: {
            encoder??=device.createCommandEncoder();
            const group=resources.get(id);
            const pass=code===8 ? encoder.beginComputePass() : encoder.beginRenderPass({
              depthStencilAttachment:code===12 && c ? {view:resources.get(c).binding,
                depthLoadOp:"clear",depthClearValue:1,depthStoreOp:"discard"}:undefined,
              colorAttachments:[{view:output,loadOp:"clear",storeOp:"store",
                clearValue:code===12?[0,0,0,1]:[24,16,8,0].map(shift=>((c>>>shift)&255)/255)}]});
            pass.setPipeline(group.pipeline);
            pass.setBindGroup(0,group.object);
            if (code===8) pass.dispatchWorkgroups(a,b,c);
            else if (code===12) {
              if (d) pass.setBindGroup(1,resources.get(d).object);
              pass.setVertexBuffer(0,resources.get(a).object);
              pass.setIndexBuffer(resources.get(b).object,"uint32");
              pass.drawIndexed(e,f);
            } else pass.draw(a,b);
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
  async function read(id,limit) {
    const texture=resources.get(id)?.object;
    if (closed || reading || !texture || !(texture.usage & GPUTextureUsage.STORAGE_BINDING) ||
        !(texture instanceof GPUTexture) || !new Uint32Array(app.memory.buffer,slots,512)[(id%64)*8+7])
      throw Error("Storage texture unavailable");
    reading=true;
    try {return await readRGBA8(device,texture,limit);}
    finally {reading=false;}
  }
  return {submit,close,read,get live(){return resources.size;}};
}
