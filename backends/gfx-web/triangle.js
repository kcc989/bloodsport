// One device, one canvas and one resident Bloodshot triangle slot per instance.
export async function triangleTarget(canvas, device, code) {
  const context = canvas.getContext("webgpu");
  if (!context) throw new Error("WebGPU canvas unavailable");
  const format = navigator.gpu.getPreferredCanvasFormat();
  const module = device.createShaderModule({code});
  const pipeline = await device.createRenderPipelineAsync({
    layout: "auto",
    vertex: {module, entryPoint: "triangle"},
    fragment: {module, entryPoint: "triangle_color", targets: [{format}]},
  });
  const view = new Float32Array(8);
  const uniform = device.createBuffer({size: 32, usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST});
  const storage = device.createBuffer({size: 64, usage: GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_DST});
  const group = device.createBindGroup({
    layout: pipeline.getBindGroupLayout(0),
    entries: [
      {binding: 0, resource: {buffer: uniform}},
      {binding: 4, resource: {buffer: storage}},
    ],
  });
  let closed = false;
  return {
    submit(width, height, bytes) {
      if (closed) throw new Error("Target closed");
      if (width === 0 || height === 0) return false;
      for (const n of [width, height]) {
        if (!Number.isInteger(n) || n < 1 || n > device.limits.maxTextureDimension2D)
          throw new RangeError("Invalid surface extent");
      }
      if (!(bytes instanceof Uint8Array) || bytes.byteLength !== 64)
        throw new RangeError("Expected one 64-byte triangle");
      if (width !== view[4] || height !== view[5]) {
        canvas.width = view[4] = width;
        canvas.height = view[5] = height;
        context.configure({device, format});
        device.queue.writeBuffer(uniform, 0, view);
      }
      device.queue.writeBuffer(storage, 0, bytes);
      const encoder = device.createCommandEncoder();
      const pass = encoder.beginRenderPass({colorAttachments: [{
        view: context.getCurrentTexture().createView(),
        clearValue: [0.035, 0.05, 0.10, 1], loadOp: "clear", storeOp: "store",
      }]});
      pass.setPipeline(pipeline);
      pass.setBindGroup(0, group);
      pass.draw(3);
      pass.end();
      device.queue.submit([encoder.finish()]);
      return true;
    },
    close() {
      if (closed) return;
      closed = true;
      context.unconfigure();
      uniform.destroy();
      storage.destroy();
    },
  };
}
