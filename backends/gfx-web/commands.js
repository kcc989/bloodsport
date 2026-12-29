import {readRGBA8} from "./readback.js";
// The application supplies a Blood export forwarding to gfx.validate_commands.
// Resource lifetimes and pass ordering are checked there before WebGPU calls.
const depthFormats=["depth32float","depth16unorm","depth24plus"];
const comparisons=[undefined,"never","less","equal","less-equal","greater","not-equal","greater-equal","always"];
// The four shaders of gfx.Bloom, in the order of its indices. `read` gets the name
// of a file of packages/gfx and gives its text, or a promise for it.
export async function bloomShaders(read,linear=false) {
  const names=["bloom","shadow","bloom_extract","bloom_reduce","bloom_expand",linear?"bloom_linear":"bloom_grade"];
  const [head,tone,extract,reduce,expand,last]=await Promise.all(names.map(name=>read(name+".wgsl")));
  return [[head,extract],[head,reduce],[head,expand],[tone,head,last]].map(parts=>parts.join("\n"));
}
export function commandDevice(device,format,app,validate,sources,stream=false) {
  const slots=app.blood_alloc(2048,16)>>>0;
  if (!slots) throw Error("No command table");
  new Uint8Array(app.memory.buffer,slots,2048).fill(0);
  const resources=new Map(), shaders=[...sources];
  let closed=false,reading=false,checking=false,compilations=null;
  const capabilities=Object.freeze({bc1:device.features.has("texture-compression-bc"),
    timestamps:device.features.has("timestamp-query"),firstInstance:device.features.has("indirect-first-instance")});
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
  function submit(ptr,count,data,length,output,width=0,height=0,timestamps=null) {
    if (closed || checking || ![ptr,count,data,length].every(x=>Number.isInteger(x) && x>=0 && x<=0xffffffff) ||
        count>4096 || ptr%4 || ptr+32*count>app.memory.buffer.byteLength ||
        data+length>app.memory.buffer.byteLength) return false;
    const before=new Uint32Array(app.memory.buffer,ptr,count*8);
    let offscreen=false,inPass=false,queries=0;
    for (let i=0;i<count;i++) {
      const code=before[i*8];
      if (code===2 && !capabilities.bc1 && [4,5].includes(before[i*8+6])) return false;
      if (code===8 || code===24 || code===13 || (!inPass && (code===9 || code===12))) queries+=2;
      if (code===13 || code===14) inPass=code===13;
      if (code===13) offscreen=!!before[i*8+1];
      if (code===14) offscreen=false;
      if (!output && !offscreen && (code===9 || code===12 || code===13)) return false;
    }
    if (timestamps && (!capabilities.timestamps || timestamps.type!=="timestamp" || timestamps.count<queries)) return false;
    let used=0;
    const stamp=()=>timestamps?{querySet:timestamps,beginningOfPassWriteIndex:used++,endOfPassWriteIndex:used++}:undefined;
    if (count && (before[count*8-6] || before[count*8-5]) &&
        (before[count*8-6]!==width || before[count*8-5]!==height)) return false;
    if (!(stream ? validate(slots,64,ptr,count,data,length,shaders.length) : validate(slots,64,ptr,count,length,shaders.length))) return false;
    const ops=new Uint32Array(app.memory.buffer,ptr,count*8);
    const bytes=new Uint8Array(app.memory.buffer,data,length);
    let encoder,active,offsets=[0,0];
    try {
      for (let i=0;i<count-1;i++) {
        const [code,id,a,b,c,d,e,f]=ops.subarray(i*8,i*8+8);
        const label="gfx "+id;
        let object,binding,pipeline,dynamic=false;
        switch (code) {
          case 1:
            object=device.createBuffer({label,size:a,usage:GPUBufferUsage.COPY_DST | GPUBufferUsage.COPY_SRC |
              [GPUBufferUsage.STORAGE,GPUBufferUsage.UNIFORM,GPUBufferUsage.VERTEX,GPUBufferUsage.INDEX,
               GPUBufferUsage.STORAGE|GPUBufferUsage.INDIRECT][b]});
            binding={buffer:object};
            break;
          case 2: {
            const layers=((e>>>16)&255)+1,dimension=["2d","2d-array","cube"][e>>>24];
            const levels=((e>>>8)&255)+1,format=["rgba8unorm","bgra8unorm","rgba8unorm-srgb","r8unorm","bc1-rgba-unorm","bc1-rgba-unorm-srgb","rgba16float"][e&255];
            object=device.createTexture({label,size:[a,b,layers],mipLevelCount:levels,format:d===2?depthFormats[c]:d===5?"depth24plus-stencil8":format,
              sampleCount:d===4?4:d===5?c:1,
              usage:d===2 || e===6 ? GPUTextureUsage.RENDER_ATTACHMENT|GPUTextureUsage.TEXTURE_BINDING : d>=4 ? GPUTextureUsage.RENDER_ATTACHMENT : GPUTextureUsage.TEXTURE_BINDING |
                (d===3 ? GPUTextureUsage.RENDER_ATTACHMENT|GPUTextureUsage.COPY_SRC|GPUTextureUsage.COPY_DST :
                 d===1 ? GPUTextureUsage.STORAGE_BINDING|GPUTextureUsage.COPY_SRC : GPUTextureUsage.COPY_DST)});
            if (!d) {
              let width=a,height=b,offset=c;
              for (let mipLevel=0;mipLevel<levels;mipLevel++) {
                const bc=e===4 || e===5;
                const rowsPerImage=bc?height/4:height,bytesPerRow=bc?width/4*8:width*(format==="r8unorm"?1:4);
                device.queue.writeTexture({texture:object,mipLevel},bytes,{offset,bytesPerRow,rowsPerImage},[width,height,layers]);
                offset+=bytesPerRow*rowsPerImage*layers;
                width=Math.max(1,width>>1);
                height=Math.max(1,height>>1);
              }
            }
            binding=object.createView({dimension});
            break;
          }
          case 3: {
            const filter=a ? "linear":"nearest", mode=b ? "repeat":"clamp-to-edge";
            object=binding=device.createSampler({label,compare:comparisons[c],magFilter:filter,minFilter:filter,addressModeU:mode,addressModeV:mode});
            break;
          }
          case 4: case 5: {
            const module=device.createShaderModule({label:label+" shader "+a,code:shaders[a]});
            if (compilations) compilations.push(module.getCompilationInfo().then(info=>
              Array.from(info.messages,m=>({command:i,resource:id,shader:a,type:m.type,
                line:m.lineNum,column:m.linePos,offset:m.offset,length:m.length,message:m.message})),
              error=>[{command:i,resource:id,shader:a,type:"error",message:error.message}]));
            dynamic=code===5 && (e&32) ? [f?16*(f&65535):16,16*(f>>>16)].filter(Boolean) : null;
            const layout=dynamic ? device.createPipelineLayout({bindGroupLayouts:[
              device.createBindGroupLayout({entries:dynamic.map((minBindingSize,binding)=>({binding,visibility:GPUShaderStage.VERTEX|GPUShaderStage.FRAGMENT,
                buffer:{type:"uniform",hasDynamicOffset:true,minBindingSize}}))})]}) : "auto";
            const color={format:e&8192?"rgba16float":e&8?"rgba8unorm":format,blend:e&4?{
              color:{srcFactor:e&4096?"one":"src-alpha",dstFactor:"one-minus-src-alpha"},
              alpha:{srcFactor:"one",dstFactor:"one-minus-src-alpha"}}:undefined};
            const stencil=e&384?{compare:e&128?"always":"equal",passOp:e&128?"replace":"keep"}:undefined;
            object=code===4 ? device.createComputePipeline({label,layout:"auto",compute:{module,entryPoint:"cs"}}) :
              device.createRenderPipeline({label,layout,
                vertex:{module,entryPoint:"vs",buffers:b?[{arrayStride:b,attributes:[c,d].filter(Boolean).map(
                  (lanes,i)=>({format:lanes===1?"float32":"float32x"+lanes,offset:i*c*4,shaderLocation:i}))}]:[]},
                primitive:{cullMode:e&2?"back":"none"},
                multisample:{count:e&64?4:1},
                depthStencil:e&1?{format:stencil?"depth24plus-stencil8":depthFormats[(e>>>10)&3],
                  stencilFront:stencil,stencilBack:stencil,stencilWriteMask:e&128?255:0,
                  depthWriteEnabled:true,depthCompare:"less"}:undefined,
                fragment:e&512?undefined:{module,entryPoint:"fs",targets:e&16?[color,{...color,format:"rgba8unorm"}]:[color]}});
            break;
          }
          case 6:
            pipeline=resources.get(a).object;
            dynamic=resources.get(a).dynamic;
            object=device.createBindGroup({label,layout:pipeline.getBindGroupLayout(f&1),
              entries:[b,c,d,e].filter(Boolean).map((key,binding)=>({binding,resource:dynamic?{buffer:resources.get(key).object,size:dynamic[binding]}:resources.get(key).binding}))});
            break;
          case 7:
            device.queue.writeBuffer(resources.get(id).object,a,bytes,b,c);
            continue;
          case 13: {
            encoder??=device.createCommandEncoder();
            const color=(target,flags,rgba)=>({
              view:target?resources.get(target).binding:output,
              loadOp:flags&1?"load":"clear",storeOp:flags&2?"discard":"store",
              clearValue:[24,16,8,0].map(shift=>((rgba>>>shift)&255)/255),
            });
            const colorAttachments=c&256?[]:[color(id,c,d)];
            if (c&64) colorAttachments[0].resolveTarget=resources.get(a).binding;
            else if (a) colorAttachments.push(color(a,c>>>2,e));
            active=encoder.beginRenderPass({timestampWrites:stamp(),colorAttachments,depthStencilAttachment:b?{
              view:resources.get(b).binding,depthClearValue:new Float32Array(new Uint32Array([f]).buffer)[0],
              stencilLoadOp:c&128?(c&16?"load":"clear"):undefined,
              stencilStoreOp:c&128?(c&32?"discard":"store"):undefined,stencilClearValue:c&128?e:0,
              depthLoadOp:c&16?"load":"clear",depthStoreOp:c&32?"discard":"store"}:undefined});
            offsets=[0,0];
            continue;
          }
          case 14: active.end(); active=null; continue;
          case 15: active.setViewport(a,b,c,d,0,1); continue;
          case 16: active.setScissorRect(a,b,c,d); continue;
          case 17: offsets=[id,a]; continue;
          case 20: active.setStencilReference(id); continue;
          case 21: {
            encoder??=device.createCommandEncoder();
            const texture=resources.get(id).object;
            encoder.copyTextureToTexture({texture},{texture:resources.get(a).object},[texture.width,texture.height]);
            continue;
          }
          case 18: case 19:
            encoder??=device.createCommandEncoder();
            if (code===18) encoder.clearBuffer(resources.get(id).object,a,b);
            else encoder.copyBufferToBuffer(resources.get(id).object,a,resources.get(c).object,d,b);
            continue;
          case 8: case 9: case 12: case 22: case 23: case 24: {
            encoder??=device.createCommandEncoder();
            const group=resources.get(id);
            const pass=active ?? (code===8 || code===24 ? encoder.beginComputePass({timestampWrites:stamp()}) : encoder.beginRenderPass({timestampWrites:stamp(),
              depthStencilAttachment:code===12 && c ? {view:resources.get(c).binding,
                depthLoadOp:"clear",depthClearValue:1,depthStoreOp:"discard"}:undefined,
              colorAttachments:[{view:output,loadOp:"clear",storeOp:"store",
                clearValue:code===12?[0,0,0,1]:[24,16,8,0].map(shift=>((c>>>shift)&255)/255)}]}));
            pass.setPipeline(group.pipeline);
            pass.setBindGroup(0,group.object,group.dynamic?offsets.slice(0,group.dynamic.length):[]);
            if (code===8) pass.dispatchWorkgroups(a,b,c);
            else if (code===24) pass.dispatchWorkgroupsIndirect(resources.get(e).object,f);
            else if (code===22) pass.drawIndirect(resources.get(e).object,f);
            else if (code===12 || code===23) {
              if (d) pass.setBindGroup(1,resources.get(d).object);
              pass.setVertexBuffer(0,resources.get(a).object);
              pass.setIndexBuffer(resources.get(b).object,"uint32");
              if (code===23) pass.drawIndexedIndirect(resources.get(e).object,f);
              else pass.drawIndexed(e,f);
            } else pass.draw(a,b);
            if (!active) pass.end();
            continue;
          }
          case 10: drop(id); continue;
          default: throw Error("Unknown command");
        }
        resources.set(id,{object,binding,pipeline,dynamic});
      }
      if (encoder) device.queue.submit([encoder.finish()]);
      return true;
    } catch (error) {close(); throw error;}
  }
  async function read(id,limit) {
    const texture=resources.get(id)?.object;
    if (closed || checking || reading || !texture || !(texture.usage & GPUTextureUsage.COPY_SRC) ||
        !(texture instanceof GPUTexture) || !new Uint32Array(app.memory.buffer,slots,512)[(id%64)*8+7])
      throw Error("Texture unavailable");
    reading=true;
    try {return await readRGBA8(device,texture,limit);}
    finally {reading=false;}
  }
  async function readBuffer(id,offset,size,limit) {
    const src=resources.get(id)?.object;
    if (closed || checking || reading || !(src instanceof GPUBuffer)) throw Error("Buffer unavailable");
    if (![offset,size,limit].every(Number.isSafeInteger) || offset<0 || size<=0 || offset%4 ||
        size%4 || size>limit || offset>src.size-size) throw RangeError("Buffer read range");
    const buffer=device.createBuffer({size,usage:GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ});
    reading=true;
    try {
      const encoder=device.createCommandEncoder();
      encoder.copyBufferToBuffer(src,offset,buffer,0,size);
      device.queue.submit([encoder.finish()]);
      await buffer.mapAsync(GPUMapMode.READ);
      const result=new Uint8Array(buffer.getMappedRange()).slice();
      buffer.unmap();
      return result;
    } finally {reading=false; buffer.destroy();}
  }
  // Diagnostic path. Pop all scopes before yielding to unrelated queue work.
  async function submitChecked(...args) {
    if (closed || checking) return {ok:false,stage:"state",message:closed?"closed":"pending"};
    const scopes=["internal","out-of-memory","validation"];
    for (const name of scopes) device.pushErrorScope(name);
    let ok=false,failure;
    const pending=[];
    compilations=pending;
    try {ok=submit(...args);} catch (error) {failure=error;}
    compilations=null;
    checking=true;
    try {
      const errors=await Promise.all(scopes.map(()=>device.popErrorScope()));
      const diagnostics=(await Promise.all(pending)).flat();
      const error=failure || errors.find(Boolean) || diagnostics.find(d=>d.type==="error");
      if (error) {
        close();
        return {ok:false,stage:"device",message:error.message,diagnostics};
      }
      return ok?{ok:true,diagnostics}:{ok:false,stage:"preflight",message:"Invalid batch, unsupported format or insufficient query range"};
    } catch (error) {
      close();
      return {ok:false,stage:"scope",message:error.message};
    } finally {checking=false;}
  }
  return {submit,submitChecked,capabilities,close,read,readBuffer,get live(){return resources.size;}};
}
