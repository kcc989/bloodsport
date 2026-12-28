// Immutable index stream shared by all instances. Optional receiver indices
// follow the caster indices and address vertices after the final instance.
export async function litTarget(canvas, device, code, indices, stride, capacity, casterCount, receivers,
    {bind = null, joints = 0, shadowSize = 1024} = {}) {
  const max = device.limits.maxStorageBufferBindingSize;
  if (![stride, capacity, casterCount, receivers].every(Number.isSafeInteger) ||
      stride < 1 || capacity < 1 || receivers < 0 || !(indices instanceof Uint32Array) ||
      casterCount < 3 || casterCount % 3 || casterCount > indices.length ||
      indices.length % 3 || !indices.subarray(0, casterCount).every(i => i < stride) ||
      !indices.subarray(casterCount).every(i => i >= stride && i < stride + receivers) ||
      16 * (stride * capacity + receivers) > max || indices.byteLength > device.limits.maxBufferSize)
    throw RangeError("Invalid draw ranges");
  if (![256, 512, 1024, 2048].includes(shadowSize) ||
      !Number.isInteger(joints) || joints < 0 || joints > 64 ||
      (joints && (!(bind instanceof Uint8Array) || bind.length !== stride*48 ||
        bind.length > max || capacity*joints*48 > max ||
        Math.ceil(stride*capacity/64) > device.limits.maxComputeWorkgroupsPerDimension)))
    throw RangeError("Invalid palette or shadow size");
  if (joints) {
    const data = new DataView(bind.buffer, bind.byteOffset, bind.length);
    for (let i = 0; i < stride*48; i += 48) {
      let total = 0;
      for (let k = 0; k < 4; k++) {
        const weight = data.getFloat32(i+28+4*k, true);
        if (data.getUint32(i+12+4*k, true) >= joints || !(weight >= 0 && weight <= 1))
          throw RangeError("Invalid joint influence");
        if (k < 3 && !Number.isFinite(data.getFloat32(i+4*k, true)))
          throw RangeError("Invalid position");
        total += weight;
      }
      if (Math.abs(total-1) > 0.0001) throw RangeError("Invalid joint weights");
    }
  }
  const tail = indices.length - casterCount;
  const format = navigator.gpu.getPreferredCanvasFormat();
  const context = canvas.getContext("webgpu");
  if (!context) throw Error("WebGPU canvas unavailable");
  const module = device.createShaderModule({code});
  const pipeline = (name, depth) => device.createRenderPipelineAsync({
    layout: "auto", vertex: {module, entryPoint: name},
    fragment: depth ? undefined : {module, entryPoint: "shade", targets: [{format}]},
    depthStencil: {format: "depth32float", depthWriteEnabled: true, depthCompare: "less"},
  });
  const [sun, color] = await Promise.all([pipeline("caster", true), pipeline("surface", false)]);
  const compute = joints ? await device.createComputePipelineAsync({
    layout: "auto", compute: {module, entryPoint: "skin"},
  }) : null;
  const buffer = (size, usage) => device.createBuffer({size, usage: usage | GPUBufferUsage.COPY_DST});
  const texture = (w, h, usage = 0) => device.createTexture({size: [w, h], format: "depth32float",
    usage: GPUTextureUsage.RENDER_ATTACHMENT | usage});
  const index = buffer(indices.byteLength, GPUBufferUsage.INDEX);
  device.queue.writeBuffer(index, 0, indices);
  const view = buffer(112, GPUBufferUsage.UNIFORM);
  const positions = buffer(16 * (stride * capacity + receivers), GPUBufferUsage.STORAGE);
  let rows, palette, group;
  if (compute) {
    rows = buffer(bind.length, GPUBufferUsage.STORAGE);
    device.queue.writeBuffer(rows, 0, bind);
    palette = buffer(capacity*joints*48, GPUBufferUsage.STORAGE);
    group = device.createBindGroup({layout: compute.getBindGroupLayout(0), entries: [
      {binding: 0, resource: {buffer: view}}, {binding: 3, resource: {buffer: rows}},
      {binding: 4, resource: {buffer: palette}}, {binding: 5, resource: {buffer: positions}},
    ]});
  }
  const shadow = texture(shadowSize, shadowSize, GPUTextureUsage.TEXTURE_BINDING);
  const lightView = shadow.createView();
  const entries = [{binding: 0, resource: {buffer: view}}, {binding: 1, resource: {buffer: positions}}];
  const caster = device.createBindGroup({layout: sun.getBindGroupLayout(0), entries});
  const surface = device.createBindGroup({layout: color.getBindGroupLayout(0),
    entries: [...entries, {binding: 2, resource: lightView}]});
  let depth, closed = false;
  return {
    submit(w, h, constants, vertices, transforms = null) {
      if (closed) throw Error("Target closed");
      if (w === 0 || h === 0) return false;
      if (![w, h].every(d => Number.isInteger(d) && d > 0 && d <= device.limits.maxTextureDimension2D) ||
          !(constants instanceof Uint8Array) || constants.length !== 112 ||
          !(vertices instanceof Uint8Array)) throw RangeError("Bad frame");
      const header = new DataView(constants.buffer, constants.byteOffset);
      const n = header.getUint32(100, true);
      if (header.getUint32(96, true) !== stride || n > capacity ||
          header.getUint32(108, true) !== joints ||
          (compute && (!(transforms instanceof Uint8Array) || transforms.length !== n*joints*48)) ||
          vertices.length !== 16 * ((compute ? 0 : stride * n) + receivers)) throw RangeError("Bad instance buffer");
      if (w !== depth?.width || h !== depth?.height) {
        depth?.destroy();
        canvas.width = w;
        canvas.height = h;
        context.configure({device, format});
        depth = texture(w, h);
      }
      device.queue.writeBuffer(view, 0, constants);
      if (vertices.length) device.queue.writeBuffer(positions, compute ? n*stride*16 : 0, vertices);
      if (compute && n) device.queue.writeBuffer(palette, 0, transforms);
      const encoder = device.createCommandEncoder();
      if (compute && n) {
        const pass = encoder.beginComputePass();
        pass.setPipeline(compute);
        pass.setBindGroup(0, group);
        pass.dispatchWorkgroups(Math.ceil(n * stride / 64));
        pass.end();
      }
      for (const shadows of [true, false]) {
        if (shadows && (!n || !header.getUint32(104, true))) continue;
        const pass = encoder.beginRenderPass({
          colorAttachments: shadows ? [] : [{view: context.getCurrentTexture().createView(),
            loadOp: "clear", storeOp: "store", clearValue: [0.05, 0.085, 0.15, 1]}],
          depthStencilAttachment: {view: shadows ? lightView : depth.createView(),
            depthLoadOp: "clear", depthClearValue: 1, depthStoreOp: shadows ? "store" : "discard"},
        });
        pass.setPipeline(shadows ? sun : color);
        pass.setBindGroup(0, shadows ? caster : surface);
        pass.setIndexBuffer(index, "uint32");
        if (n) pass.drawIndexed(casterCount, n);
        if (!shadows && tail) pass.drawIndexed(tail, 1, casterCount, stride * (n - 1));
        pass.end();
      }
      device.queue.submit([encoder.finish()]);
      return true;
    },
    close() {
      if (closed) return;
      closed = true;
      context.unconfigure();
      depth?.destroy();
      for (const resource of [rows, palette, shadow, positions, index, view]) resource?.destroy();
    },
  };
}
