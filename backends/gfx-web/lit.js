// Immutable index stream shared by all instances. Optional receiver indices
// follow the caster indices and address vertices after the final instance.
// Cache immutable mesh streams and their material per device. Caller-supplied
// revisions must change with geometry, morph offsets or atlas contents. Reject a full cache
// instead of destroying live resources. Eviction requires all leases closed.
export function litCache(device, capacity) {
  if (!Number.isSafeInteger(capacity) || capacity < 1) throw RangeError("Invalid capacity");
  const slots = new Map();
  return {
    device,
    acquire(key, shape, create) {
      if (!key) throw RangeError("Missing mesh revision");
      let entry = slots.get(key);
      const hit = !!entry;
      if (!entry) {
        if (slots.size >= capacity) throw RangeError("Cache full");
        entry = {shape, resources: create(), refs: 0};
        slots.set(key, entry);
      }
      if (entry.shape !== shape) throw RangeError("Mismatched mesh revision");
      entry.refs++;
      let live = true;
      return {hit, ...entry.resources, release() {
        if (live) entry.refs--;
        live = false;
      }};
    },
    evict(key) {
      const entry = slots.get(key);
      if (!entry || entry.refs) return false;
      for (const r of Object.values(entry.resources)) r?.destroy();
      return slots.delete(key);
    },
  };
}

// Resolve the packaged shader beside this module even when imported from a
// nested page. Callers can still pass their own WGSL string to litTarget.
export async function litShader(url=new URL("./lit.wgsl",import.meta.url)) {
  const response=await fetch(url);
  if (!response.ok) throw Error("lit.wgsl HTTP "+response.status+" at "+response.url);
  const code=await response.text();
  if (!code.trim() || code.trimStart().startsWith("<")) throw Error("Expected WGSL at "+response.url);
  return code;
}

// Required core limits for the paint pipeline, including its morph compute pass.
export function checkSurfaceLimits(limits) {
  for (const [name,need] of Object.entries({maxBindingsPerBindGroup:13,
      maxSampledTexturesPerShaderStage:5, maxSamplersPerShaderStage:1,
      maxUniformBufferBindingSize:3232, maxStorageBuffersPerShaderStage:5,
      maxComputeInvocationsPerWorkgroup:64, maxComputeWorkgroupSizeX:64})) {
    if (!(limits[name]>=need)) throw RangeError("lit paint requires "+name+" >= "+need+", got "+limits[name]);
  }
}

export function checkFullLimits(limits) {
  checkSurfaceLimits(limits);
  for (const [name,need] of Object.entries({maxBindingsPerBindGroup:14,
      maxUniformBuffersPerShaderStage:2,maxUniformBufferBindingSize:11520,maxBufferSize:11520}))
    if (!(limits[name]>=need)) throw RangeError("gfx full lights requires "+name+" >= "+need+", got "+limits[name]);
}

function validateLights(header,base,count) {
  for (let i=0;i<count;i++) {
    const q=Array.from({length:12},(_,j)=>header.getFloat32(base+i*48+j*4,true));
    const norm=q[8]*q[8]+q[9]*q[9]+q[10]*q[10];
    if (!q.every(v=>Number.isFinite(v) && Math.abs(v)<=65504) ||
        q.slice(3,7).some(v=>v<0) || Math.abs(norm-1)>0.0001 ||
        q[7]<=0 || q[7]>1 || (q[11]!==-1 && (q[11]<0 || q[11]>=q[7])))
      throw RangeError("Invalid lamp row "+i);
  }
}

export async function litTarget(canvas, device, code, indices, stride, capacity, casterCount, receivers,
    {bind = null, normal = null, metallicRoughness = null, emissive = null, joints = 0, morph = null, shadowSize = 1024, spotShadow = false, fullLights = false, cache = null, revision = "default",
     atlas = {width: 1, height: 1, rgba: new Uint8Array([255,255,255,255])},
     frames = false, smooth = false, filter = "nearest", address = "clamp-to-edge", cull = "none",
     blend = "over", overlay = false, cutouts = false,
     initialLimit = Number.MAX_SAFE_INTEGER, frameLimit = Number.MAX_SAFE_INTEGER} = {}) {
  const pixelFormat = atlas.format ?? "rgba8unorm";
  if (!["rgba8unorm","rgba8unorm-srgb","bgra8unorm"].includes(pixelFormat) ||
      !["nearest","linear"].includes(filter) || !["clamp-to-edge","repeat"].includes(address) ||
      !["none","front","back"].includes(cull) || !["over","add"].includes(blend) ||
      typeof frames !== "boolean" || (frames && joints && morph===null) ||
      typeof smooth !== "boolean" || typeof overlay !== "boolean" || (smooth && !joints))
    throw RangeError("Invalid material");
  const cpuFrames = frames && !joints;
  const max = Math.min(device.limits.maxStorageBufferBindingSize,device.limits.maxBufferSize,128<<20);
  if (![stride, capacity, casterCount, receivers].every(Number.isSafeInteger) ||
      stride < 1 || capacity < 1 || receivers < 0 || !(indices instanceof Uint32Array) ||
      casterCount < 3 || casterCount % 3 || casterCount > indices.length ||
      indices.length % 3 || !indices.subarray(0, casterCount).every(i => i < stride) ||
      !indices.subarray(casterCount).every(i => i >= stride && i < stride + receivers) ||
      16 * (stride * capacity * (frames ? 3 : smooth ? 2 : 1) + receivers) > max || indices.byteLength > device.limits.maxBufferSize)
    throw RangeError("Invalid draw ranges");
  if (typeof fullLights!=="boolean" || (fullLights && !normal)) throw RangeError("Full lights require material maps");
  if (fullLights) checkFullLimits(device.limits);
  if (typeof spotShadow!=="boolean" || (spotShadow && (!normal || 2*shadowSize>device.limits.maxTextureDimension2D)))
    throw RangeError("Invalid spot atlas");
  if (![256, 512, 1024, 2048].includes(shadowSize) ||
      !Number.isInteger(joints) || joints < 0 || joints > 64 ||
      (joints && (!(bind instanceof Uint8Array) || bind.length !== stride*48 ||
        bind.length > max || capacity*joints*48 > max ||
        Math.ceil(stride*capacity/64) > Math.min(65535,device.limits.maxComputeWorkgroupsPerDimension))))
    throw RangeError("Invalid palette or shadow size");
  if (joints) {
    const data = new DataView(bind.buffer, bind.byteOffset, bind.length);
    for (let i = 0; i < stride*48; i += 48) {
      let total = 0;
      for (let k = 0; k < 4; k++) {
        const weight = data.getFloat32(i+28+4*k, true);
        if ((data.getUint32(i+12+4*k, true) & (smooth && k<3 ? 65535 : -1)) >>> 0 >= joints || !(weight >= 0 && weight <= 1))
          throw RangeError("Invalid joint influence");
        if (k < 3 && !Number.isFinite(data.getFloat32(i+4*k, true)))
          throw RangeError("Invalid position");
        total += weight;
      }
      if (Math.abs(total-1) > 0.0001) throw RangeError("Invalid joint weights");
    }
  }
  const {width, height, rgba} = atlas;
  if (![width,height].every(x => Number.isInteger(x) && x > 0 && x <= device.limits.maxTextureDimension2D)
      || !(rgba instanceof Uint8Array) || rgba.length !== width*height*4
      || ![initialLimit,frameLimit].every(x => Number.isSafeInteger(x) && x >= 0)
      || (cache && cache.device !== device)) throw RangeError("Invalid atlas, device or transfer limits");
  const targets = morph === null ? 0 : (morph.length-(frames ? 7*stride : 0))/((frames ? 9 : 3)*stride);
  if (morph !== null && (!joints || smooth || !(morph instanceof Float32Array) ||
      !Number.isInteger(targets) || targets<1 || targets>256 || stride*targets>4194304 ||
      morph.byteLength>max || capacity*targets*4>max || device.limits.maxStorageBuffersPerShaderStage<5 ||
      device.limits.maxBindingsPerBindGroup<10 || !morph.every(Number.isFinite)))
    throw RangeError("Invalid morph storage");
  if (frames && morph) for (let i=6;i<7*stride;i+=7)
    if (Math.abs(morph[i])!==1) throw RangeError("Invalid tangent handedness");
  if (cutouts && (!normal || fullLights)) throw RangeError("Cutouts require surface maps and up to 16 local lights");
  if (!normal && (metallicRoughness!==null || emissive!==null)) throw RangeError("Missing surface frame maps");
  if (normal!==null) {
    checkSurfaceLimits(device.limits);
    if (!frames || pixelFormat!=="rgba8unorm-srgb" || casterCount>16777216)
      throw RangeError("Surface maps require frames and an sRGB atlas");
    const map=(input,name,format)=>{
      const data=input ?? {width:1,height:1,rgba:new Uint8Array([255,255,255,255])};
      if (![data.width,data.height].every(x=>Number.isInteger(x) && x>0 && x<=device.limits.maxTextureDimension2D) ||
          !(data.rgba instanceof Uint8Array) || data.rgba.length!==data.width*data.height*4 ||
          (data.format ?? format)!==format) throw RangeError("Invalid "+name+" map, expected "+format);
      return data;
    };
    normal=map(normal,"normal","rgba8unorm");
    metallicRoughness=map(metallicRoughness,"metallicRoughness","rgba8unorm");
    emissive=map(emissive,"emissive","rgba8unorm-srgb");
  }
  const maps=[normal,metallicRoughness,emissive].filter(Boolean);
  const cost = maps.reduce((sum,m)=>sum+m.rgba.length,0) + (morph?.byteLength ?? 0) +
    indices.byteLength + (joints ? bind.length : 0) + rgba.length;
  const tail = indices.length - casterCount;
  const format = navigator.gpu.getPreferredCanvasFormat();
  const context = canvas.getContext("webgpu");
  if (!context) throw Error("WebGPU canvas unavailable");
  let module, scoped;
  device.pushErrorScope("validation");
  try { module = device.createShaderModule({code,label:"gfx lit"}); }
  finally { scoped=device.popErrorScope(); }
  const error=await scoped;
  const diagnostics=(await module.getCompilationInfo()).messages.filter(m=>m.type==="error");
  if (diagnostics.length) throw new Error(diagnostics.map(m=>
    "lit.wgsl "+m.lineNum+":"+m.linePos+" "+m.message).join("\n"));
  if (error) throw Error(error.message);
  const pipeline = (name, depth) => device.createRenderPipelineAsync({
    layout: "auto", primitive: {cullMode: cull}, vertex: {module, entryPoint: name},
    fragment: depth ? (cutouts ? {module,entryPoint:"mask_depth",targets:[]} : undefined) : {module, entryPoint: fullLights ? "paint_full" : normal ? "paint" : "shade", targets: [{format}]},
    depthStencil: {format: "depth32float", depthWriteEnabled: true, depthCompare: "less"},
  });
  const [sun, color] = await Promise.all([pipeline(cutouts ? "mask_caster" : "caster", true), pipeline("surface", false)]);
  const translucent = smooth ? await device.createRenderPipelineAsync({
    layout: "auto", vertex: {module, entryPoint: "streak"},
    fragment: {module, entryPoint: "glow", targets: [{format, blend: {
      color: {srcFactor:"one", dstFactor: blend === "add" ? "one" : "one-minus-src-alpha"},
      alpha: {srcFactor:"one", dstFactor:"one-minus-src-alpha"},
    }}]},
    depthStencil: {format:"depth32float", depthWriteEnabled:false,
      depthCompare: overlay ? "always" : "less-equal"},
  }) : null;
  const compute = joints ? await device.createComputePipelineAsync({
    layout: "auto", compute: {module, entryPoint: targets ? "morph_skin" : "skin"},
  }) : null;
  const buffer = (size, usage) => device.createBuffer({size, usage: usage | GPUBufferUsage.COPY_DST});
  const texture = (w, h, usage = 0) => device.createTexture({size: [w, h], format: "depth32float",
    usage: GPUTextureUsage.RENDER_ATTACHMENT | usage});
  const pool = cache ?? litCache(device, 1);
  const shape = [stride, joints, targets, indices.length, casterCount, receivers, width, height, pixelFormat, smooth, frames, ...maps.flatMap(m=>[m.width,m.height])].join("/");
  const lease = pool.acquire(revision, shape, () => {
    if (cost > initialLimit) throw RangeError("Initial transfer budget exceeded");
    const index = buffer(indices.byteLength, GPUBufferUsage.INDEX);
    device.queue.writeBuffer(index, 0, indices);
    const rows = compute ? buffer(bind.length, GPUBufferUsage.STORAGE) : null;
    if (rows) device.queue.writeBuffer(rows, 0, bind);
    function upload(map,format) {
      if (!map) return null;
      const {width,height,rgba}=map;
      const texture=device.createTexture({size:[width,height],format,
        usage:GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST});
      device.queue.writeTexture({texture},rgba,{bytesPerRow:width*4},[width,height]);
      return texture;
    }
    const colorMap=upload(atlas,pixelFormat);
    const offsets = targets ? buffer(morph.byteLength,GPUBufferUsage.STORAGE) : null;
    if (offsets) device.queue.writeBuffer(offsets,0,morph);
    return {index, rows, colorMap, offsets, detail:upload(normal,"rgba8unorm"),
      mr:upload(metallicRoughness,"rgba8unorm"), glow:upload(emissive,"rgba8unorm-srgb")};
  });
  const {index, rows, colorMap} = lease;
  const additional=fullLights ? buffer(11520,GPUBufferUsage.UNIFORM) : null;
  const view = buffer(3232, GPUBufferUsage.UNIFORM);
  const particles = smooth ? device.createBindGroup({layout: translucent.getBindGroupLayout(0),
    entries: [{binding:0, resource:{buffer:view}}]}) : null;
  const sampler = device.createSampler({minFilter:filter, magFilter:filter,
    addressModeU:address, addressModeV:address});
  const positions = buffer(16 * (stride * capacity * (frames ? 3 : smooth ? 2 : 1) + receivers), GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_SRC);
  const coefficients = targets ? buffer(capacity*targets*4,GPUBufferUsage.STORAGE) : null;
  let palette, group;
  if (compute) {
    palette = buffer(capacity*joints*48, GPUBufferUsage.STORAGE);
    group = device.createBindGroup({layout: compute.getBindGroupLayout(0), entries: [
      {binding: 0, resource: {buffer: view}}, {binding: 3, resource: {buffer: rows}},
      {binding: 4, resource: {buffer: palette}}, {binding: 5, resource: {buffer: positions}},
      ...(targets ? [{binding:8,resource:{buffer:lease.offsets}},
                     {binding:9,resource:{buffer:coefficients}}] : []),
    ]});
  }
  const shadow = texture(spotShadow ? shadowSize*2 : shadowSize, shadowSize, GPUTextureUsage.TEXTURE_BINDING);
  const lightView = shadow.createView();
  const entries = [{binding: 0, resource: {buffer: view}}, {binding: 1, resource: {buffer: positions}}];
  const caster = device.createBindGroup({layout: sun.getBindGroupLayout(0), entries:cutouts ?
    [...entries,{binding:6,resource:colorMap.createView()},{binding:7,resource:sampler}] : entries});
  const surface = device.createBindGroup({layout: color.getBindGroupLayout(0),
    entries: [...entries, {binding: 2, resource: lightView}, {binding: 6, resource: colorMap.createView()},
      {binding:7, resource:sampler}, ...(normal ? [
        {binding:10,resource:lease.detail.createView()}, {binding:11,resource:lease.mr.createView()},
        {binding:12,resource:lease.glow.createView()}] : []),
      ...(additional ? [{binding:13,resource:{buffer:additional}}] : [])]});
  function render(encoder,shadows,{n,ends,lod,strips,placed,sky,spot}) {
    const pass = encoder.beginRenderPass({
      colorAttachments: shadows ? [] : [{view: context.getCurrentTexture().createView(),
        loadOp: "clear", storeOp: "store", clearValue: sky}],
      depthStencilAttachment: {view: shadows ? lightView : depth.createView(),
        depthLoadOp: "clear", depthClearValue: 1, depthStoreOp: shadows ? "store" : "discard"},
    });
    pass.setPipeline(shadows ? sun : color);
    pass.setBindGroup(0, shadows ? caster : surface);
    pass.setIndexBuffer(index, "uint32");
    if (shadows && spotShadow) {
      if (spot) {
        pass.setViewport(shadowSize,0,shadowSize,shadowSize,0,1);
        pass.setScissorRect(shadowSize,0,shadowSize,shadowSize);
        if (cutouts) {
          let first=0;
          for(let i=0;i<ends.length;i++) {
            pass.drawIndexed(ends[i]-first,n,first,0,(8+i)*n);
            first=ends[i];
          }
        } else pass.drawIndexed(casterCount,n,0,0,n);
      }
      pass.setViewport(0,0,shadowSize,shadowSize,0,1);
      pass.setScissorRect(0,0,shadowSize,shadowSize);
    }
    if (n && lod) {
      const actors=placed || n;
      const fineIndices=lod.fineIndices;
      const fineInstances=shadows && lod.fineShadows ? actors : lod.fineInstances;
      if (fineInstances) pass.drawIndexed(fineIndices,fineInstances);
      if (fineInstances<actors) pass.drawIndexed(casterCount-fineIndices,actors-fineInstances,fineIndices,0,fineInstances);
    } else if (n && (!shadows || cutouts) && normal) {
      let first=0;
      for(let i=0;i<ends.length;i++) {
        pass.drawIndexed(ends[i]-first,n,first,0,i*n);
        first=ends[i];
      }
    } else if (n) pass.drawIndexed(casterCount, placed || n);
    if (!shadows && tail) pass.drawIndexed(tail, 1, casterCount, stride * (n - 1) + placed);
    if (!shadows && strips) {
      pass.setPipeline(translucent);
      pass.setBindGroup(0, particles);
      pass.draw(6, strips);
    }
    pass.end();
  }
  function record(packet) {
    const {n}=packet;
    retained=null;
    const encoder = device.createCommandEncoder();
    if (compute && n) {
      const pass = encoder.beginComputePass();
      pass.setPipeline(compute);
      pass.setBindGroup(0, group);
      pass.dispatchWorkgroups(Math.ceil(n * stride / 64));
      pass.end();
    }
    if (n && packet.shadows) render(encoder,true,packet);
    render(encoder,false,packet);
    device.queue.submit([encoder.finish()]);
    retained=packet;
    active = n*stride;
    return true;
  }
  let retained=null;
  let depth, closed = false, reading = false, active = 0;
  return {
    initialBytes: lease.hit ? 0 : cost,
    submit(w, h, constants, vertices, transforms = null, weights = null, lod = null) {
      if (closed) throw Error("Target closed");
      if (w === 0 || h === 0) return false;
      if (![w, h].every(d => Number.isInteger(d) && d > 0 && d <= device.limits.maxTextureDimension2D) ||
          !(constants instanceof Uint8Array) || constants.length < 112 ||
          !(vertices instanceof Uint8Array)) throw RangeError("Bad frame");
      const header = new DataView(constants.buffer, constants.byteOffset);
      const strips = smooth && constants.length >= 160 ? header.getUint32(156,true) : 0;
      const translated=header.getFloat32(92,true)===-1;
      const n = header.getUint32(100, true);
      const placed=translated ? vertices.length/16-receivers : 0;
      if (translated) {
        if (!compute || smooth || frames || normal || !n ||
            !Number.isInteger(placed) || placed<=0 || placed>(capacity-n)*stride)
          throw RangeError("Invalid placement layout");
        const rows=new DataView(vertices.buffer,vertices.byteOffset,vertices.length);
        for (let i=0;i<placed*16;i+=16) {
          if (rows.getUint32(i+12,true)>=n || !Number.isFinite(rows.getFloat32(i,true)) ||
              !Number.isFinite(rows.getFloat32(i+4,true)) || !Number.isFinite(rows.getFloat32(i+8,true)))
            throw RangeError("Invalid placement");
        }
      }
      const ends=[];
      let spot=false,extra=0;
      let sky=[0.05,0.085,0.15,1];
      if (normal) {
        const mode=header.getFloat32(92,true);
        const groups=mode===9 || mode===10 || mode===11 || mode===12;
        const full=mode===13 || mode===14 || mode===15 || mode===16;
        const maskedSpot=cutouts && mode===7.5;
        spot=maskedSpot || mode===7 || mode===8 || mode===11 || mode===12 || mode===15 || mode===16;
        const air=mode===4 || mode===6 || mode===8 || mode===10 || mode===12 || mode===14 || mode===16;
        const lamps=mode===5 || mode===6 || groups || full || spot;
        if (lamps) {
          if (constants.length<592) throw RangeError("Invalid lamp size");
          let count=header.getFloat32(136,true);
          if (!Number.isInteger(count) || count<0 || count>(full?256:16)) throw RangeError("Invalid lamp count");
          if (full) {
            if (!additional) throw RangeError("Full lights disabled");
            extra=48*Math.max(0,count-16);
            count=Math.min(16,count);
            if (constants.length!==1376+extra) throw RangeError("Invalid full light size");
            validateLights(header,1376,extra/48);
          } else if (constants.length!==(groups?2944:maskedSpot?1440:spot?1376:592+48*count))
            throw RangeError("Invalid lamp count");
          const slot=header.getFloat32(140,true);
          if (spot) {
            if (!spotShadow || !Number.isInteger(slot) || slot<0 || slot>=count) throw RangeError("Invalid spot slot");
            const outer=header.getFloat32(592+48*slot+44,true);
            const [near,far,bias,debug]=Array.from({length:4},(_,i)=>header.getFloat32(1360+i*4,true));
            if (!(outer>=Math.fround(.05) && outer<=Math.fround(.9999) && near>=Math.fround(.001) &&
                  far>near && far<=65504 && bias>=0 && bias<near && (debug===0 || debug===1)))
              throw RangeError("Invalid spot projection");
          }
          validateLights(header,592,count);
          if (groups) {
            const parts=header.getUint32(156,true);
            if (!parts || parts>8) throw RangeError("Invalid receiver ranges");
            let used=0;
            for (let j=0;j<2;j++) {
              const mask=header.getFloat32(1376+8*j,true), n=header.getFloat32(1380+8*j,true);
              if (!Number.isInteger(mask) || mask<0 || mask>=2**parts || (mask&used) ||
                  !Number.isInteger(n) || n<0 || n>16 || (!mask && (!j || n)))
                throw RangeError("Invalid receiver mask or count");
              used|=mask;
              const base=1408+j*768;
              validateLights(header,base,n);
              if (mask && spot && (slot>=n || !constants.subarray(base+48*slot,base+48*slot+48)
                    .every((v,k)=>v===constants[592+48*slot+k])))
                throw RangeError("Receiver shadow light mismatch");
            }
          }
        }
        if (air) {
          if (!lamps && constants.length!==592) throw RangeError("Invalid fog size");
          const fog=Array.from({length:12},(_,i)=>header.getFloat32(544+4*i,true));
          if (fog[11]!==1 || !fog.every((x,i)=>Number.isFinite(x) &&
              x>=(i===2 ? -65504 : 0) && x<=(i>=7 ? 1 : 65504)))
            throw RangeError("Invalid fog profile");
          sky=fog.slice(8);
        }
        if (cutouts) {
          if ((!maskedSpot && mode!==3.5) || constants.length!==(maskedSpot?1440:608)) throw RangeError("Invalid cutout packet");
          for(let i=0;i<16;i++) {
            const v=header.getFloat32(constants.length-64+i*4,true);
            if (!Number.isFinite(v) || v<0 || (i<8 && v>1)) throw RangeError("Invalid alpha test");
          }
        }
        if ((!air && !lamps && mode!==3 && !cutouts) || constants.length<160) throw RangeError("Invalid surface header");
        const axis=Array.from({length:4},(_,i)=>header.getFloat32(64+4*i,true));
        const power=axis.slice(0,3).reduce((v,x)=>v+x*x,0);
        const light=Array.from({length:11},(_,i)=>header.getFloat32(112+4*i,true));
        if (!(Math.fround(power)>0 && Number.isFinite(Math.fround(power)) && axis[3]>0 && Number.isFinite(axis[3])) ||
            !light.every(v=>v>=0 && v<=65504) || !light[3] || light[3]>64 || light[4]>8 || light[5]>8)
          throw RangeError("Invalid material lighting");
        const count=header.getUint32(156,true);
        if (!count || count>8 || (mode===3 && constants.length!==160+count*48)) throw RangeError("Invalid material count");
        for(let i=0;i<count;i++) {
          const row=Array.from({length:12},(_,j)=>header.getFloat32(160+i*48+j*4,true));
          const end=row[11];
          if (!row.every((v,j)=>Number.isFinite(v) && v>=0 && (j===11 || v<=65504)) ||
              row[3]>1 || row[4]>1 || row[5]>8 || !row[6] || row[6]>4096 || (row[7]&128) ||
              (row[7]&15)>8 || (row[7]&15)===1 || !Number.isInteger(row[7]) || end<=(ends.at(-1)??0) || end>casterCount || end%3)
            throw RangeError("Invalid material row "+i);
          ends.push(end);
        }
        if (ends.at(-1)!==casterCount) throw RangeError("Incomplete material partition");
      } else if (header.getFloat32(92,true) !== (translated ? -1 : frames ? 2 : Number(smooth)) || strips > 64 ||
          constants.length !== (smooth ? 160+48*strips : 112)) throw RangeError("Invalid lighting");
      if (lod!==null && (normal || !Number.isInteger(lod.fineIndices) || lod.fineIndices<=0 ||
          lod.fineIndices>=casterCount || lod.fineIndices%3 || !Number.isInteger(lod.fineInstances) ||
          lod.fineInstances<0 || lod.fineInstances>(placed || n) ||
          (lod.fineShadows!==undefined && typeof lod.fineShadows!=="boolean"))) throw RangeError("Invalid index LOD split");
      if (header.getUint32(96, true) !== stride || n > capacity ||
          header.getUint32(108, true) !== joints ||
          (compute && (!(transforms instanceof Uint8Array) || transforms.length !== n*joints*48)) ||
          vertices.length !== 16 * ((compute ? 0 : stride * n * (cpuFrames ? 3 : 1)) + receivers + placed)) throw RangeError("Bad instance buffer");
      if (targets ? (!(weights instanceof Float32Array) || weights.length!==n*targets ||
          !weights.every(Number.isFinite)) : weights!==null) throw RangeError("Invalid morph weights");
      if ((weights?.byteLength ?? 0) + constants.length + vertices.length + (compute ? transforms.length : 0) > frameLimit)
        throw RangeError("Frame transfer budget exceeded");
      if (w !== depth?.width || h !== depth?.height) {
        const next=texture(w,h);
        canvas.width = w;
        canvas.height = h;
        try { context.configure({device, format}); }
        catch (error) { next.destroy(); throw error; }
        depth?.destroy();
        depth=next;
      }
      retained=null;
      if (extra) {
        device.queue.writeBuffer(view,0,constants.subarray(0,1376));
        device.queue.writeBuffer(additional,0,constants.subarray(1376));
      } else {
        device.queue.writeBuffer(view, 0, constants);
      }
      // CPU frame stream = active LitVertex rows, receiver rows, then
      // normal/padding and tangent/handedness float4 pairs. The shader
      // addresses these pairs relative to the end of the capacity buffer.
      if (cpuFrames && n) {
        const size = n * stride * 32;
        const split = vertices.byteLength - size;
        device.queue.writeBuffer(positions, 0, vertices.subarray(0, split));
        device.queue.writeBuffer(positions, positions.size - size, vertices.subarray(split));
      } else if (vertices.length) device.queue.writeBuffer(positions, compute ? n*stride*16 : 0, vertices);
      if (targets && n) device.queue.writeBuffer(coefficients,0,weights);
      if (compute && n) device.queue.writeBuffer(palette, 0, transforms);
      const packet={n,shadows:header.getUint32(104,true),ends,strips,placed,sky,spot,lod:lod && {fineIndices:lod.fineIndices,fineInstances:lod.fineInstances,fineShadows:lod.fineShadows}};
      return record(packet);
    },
    // Change only the joint matrices. Morph weights, placement and receiver
    // rows, lights, camera, material and draw order all remain in effect.
    repose(transforms) {
      if (closed || !retained || canvas.width!==depth.width || canvas.height!==depth.height)
        throw Error("No retained frame at this size");
      if (!compute || !retained.n || !(transforms instanceof Uint8Array) ||
          transforms.length!==retained.n*joints*48 || transforms.length>frameLimit)
        throw RangeError("Invalid replacement palette");
      device.queue.writeBuffer(palette,0,transforms);
      return record(retained);
    },
    // Camera-only submission. Caller ensures the same list, draw order,
    // pose, light projection, material table and output size remain valid.
    redraw(camera) {
      if (closed || !retained || canvas.width!==depth.width || canvas.height!==depth.height)
        throw Error("No retained frame at this size");
      if (!(camera instanceof Uint8Array) || camera.length!==64 || frameLimit<64)
        throw RangeError("Expected 64 camera bytes");
      const data=new DataView(camera.buffer,camera.byteOffset,64);
      for(let i=0;i<64;i+=4) if (!Number.isFinite(data.getFloat32(i,true))) throw RangeError("Invalid camera");
      if (data.getFloat32(44,true)<=0 || data.getFloat32(60,true)<=data.getFloat32(44,true))
        throw RangeError("Invalid camera clip range");
      const encoder=device.createCommandEncoder();
      render(encoder,false,retained);
      device.queue.writeBuffer(view,0,camera);
      device.queue.submit([encoder.finish()]);
      return true;
    },
    // Snapshot the last submitted instance prefix. Queue the copy before
    // yielding so the next submission can safely reuse the position buffer.
    async readVertices(limit,includeFrames=false) {
      if (includeFrames && !frames) throw RangeError("No surface frames");
      const prefix = active*16;
      const size = includeFrames ? prefix*3 : prefix;
      if (closed || reading || !size) throw Error("No available vertices");
      if (!Number.isSafeInteger(limit) || size>limit) throw RangeError("Readback budget");
      const stage=device.createBuffer({size,usage:GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ});
      reading=true;
      try {
        const encoder=device.createCommandEncoder();
        encoder.copyBufferToBuffer(positions,0,stage,0,prefix);
        if (includeFrames) encoder.copyBufferToBuffer(positions,positions.size-2*prefix,stage,prefix,2*prefix);
        device.queue.submit([encoder.finish()]);
        await stage.mapAsync(GPUMapMode.READ);
        const result=new Uint8Array(stage.getMappedRange()).slice();
        stage.unmap();
        return result;
      } finally { reading=false; stage.destroy(); }
    },
    close() {
      if (closed) return;
      closed = true;
      retained=null;
      context.unconfigure();
      depth?.destroy();
      lease.release();
      if (!cache) pool.evict(revision);
      for (const resource of [coefficients, palette, shadow, positions, view, additional]) resource?.destroy();
    },
  };
}
