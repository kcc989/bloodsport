// A target owns a single indexed mesh, its texture and a resizable depth attachment.
// The caller owns the device. All uploaded arrays are copied before this returns.
export async function meshTarget(canvas, device, code, {vertices, indices, material, rgba}) {
  const limit = device.limits.maxTextureDimension2D;
  const extent = n => Number.isInteger(n) && n > 0 && n <= limit;
  if (!(vertices instanceof Float32Array) || vertices.length % 8 ||
      !vertices.every(Number.isFinite) || vertices.byteLength > device.limits.maxBufferSize ||
      !(indices instanceof Uint32Array) || !indices.length || indices.length % 3 ||
      indices.byteLength > device.limits.maxBufferSize ||
      !indices.every(i => i < vertices.length / 8)) throw RangeError("Invalid indexed mesh");
  const {width, height, tint} = material;
  if (!extent(width) || !extent(height) || !(rgba instanceof Uint8Array) ||
      rgba.length !== width * height * 4 || !(tint instanceof Float32Array) ||
      tint.length !== 4 || !tint.every(Number.isFinite)) throw RangeError("Invalid material");

  const context = canvas.getContext("webgpu");
  if (!context) throw Error("WebGPU canvas unavailable");
  const format = navigator.gpu.getPreferredCanvasFormat();
  const module = device.createShaderModule({code});
  const pipeline = await device.createRenderPipelineAsync({
    layout: "auto",
    vertex: {module, entryPoint: "mesh", buffers: [{arrayStride: 32, attributes: [
      {shaderLocation: 0, offset: 0, format: "float32x3"},
      {shaderLocation: 1, offset: 12, format: "float32x3"},
      {shaderLocation: 2, offset: 24, format: "float32x2"},
    ]}]},
    fragment: {module, entryPoint: "shade", targets: [{format}]},
    depthStencil: {format: "depth24plus", depthWriteEnabled: true, depthCompare: "less"},
  });
  const owned = [];
  function buffer(usage, data) {
    const b = device.createBuffer({size: data?.byteLength ?? 64, usage: usage | GPUBufferUsage.COPY_DST});
    owned.push(b);
    if (data) device.queue.writeBuffer(b, 0, data);
    return b;
  }
  let depth, closed = false;
  function close() {
    if (closed) return;
    closed = true;
    context.unconfigure();
    depth?.destroy();
    for (const resource of owned) resource.destroy();
  }
  try {
    const vertexLength = vertices.length;
    const vertex = buffer(GPUBufferUsage.VERTEX, vertices);
    const index = buffer(GPUBufferUsage.INDEX, indices);
    const count = indices.length;
    const camera = buffer(GPUBufferUsage.UNIFORM);
    const color = buffer(GPUBufferUsage.UNIFORM, tint);
    const texture = device.createTexture({size: [width, height], format: "rgba8unorm",
      usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST});
    owned.push(texture);
    device.queue.writeTexture({texture}, rgba, {bytesPerRow: width * 4}, [width, height]);
    const bindings = device.createBindGroup({layout: pipeline.getBindGroupLayout(0), entries: [
      {binding: 0, resource: {buffer: camera}}, {binding: 1, resource: {buffer: color}},
      {binding: 2, resource: texture.createView()}, {binding: 3, resource: device.createSampler()},
    ]});
    return {
      close,
      // Queue a full vertex replacement before the next submit. Topology stays fixed.
      update(data) {
        if (closed) throw Error("Target closed");
        if (!(data instanceof Float32Array) || data.length !== vertexLength)
          throw RangeError("Invalid vertex count");
        for (let i = 0; i < vertexLength; i++)
          if (!Number.isFinite(data[i])) throw RangeError("Invalid vertex");
        device.queue.writeBuffer(vertex, 0, data);
      },
      submit(w, h, view) {
        if (closed) throw Error("Target closed");
        if (w === 0 || h === 0) return false;
        if (!extent(w) || !extent(h) || !(view instanceof Float32Array) ||
            view.length !== 16 || !view.every(Number.isFinite) ||
            !(view[11] > 0 && view[15] > view[11])) throw RangeError("Invalid camera or extent");
        if (!depth || w !== depth.width || h !== depth.height) {
          depth?.destroy();
          canvas.width = w;
          canvas.height = h;
          context.configure({device, format});
          depth = device.createTexture({size: [w, h], format: "depth24plus",
            usage: GPUTextureUsage.RENDER_ATTACHMENT});
        }
        device.queue.writeBuffer(camera, 0, view);
        const encoder = device.createCommandEncoder();
        const pass = encoder.beginRenderPass({
          colorAttachments: [{view: context.getCurrentTexture().createView(),
            loadOp: "clear", storeOp: "store", clearValue: [0.038, 0.065, 0.11, 1]}],
          depthStencilAttachment: {view: depth.createView(), depthLoadOp: "clear",
            depthClearValue: 1, depthStoreOp: "discard"},
        });
        pass.setPipeline(pipeline);
        pass.setBindGroup(0, bindings);
        pass.setVertexBuffer(0, vertex);
        pass.setIndexBuffer(index, "uint32");
        pass.drawIndexed(count);
        pass.end();
        device.queue.submit([encoder.finish()]);
        return true;
      },
    };
  } catch (error) {
    close();
    throw error;
  }
}
