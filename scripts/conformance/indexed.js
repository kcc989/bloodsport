import {drawList} from "./list.js";

// Rehydrate from a CPU-owned packet. Each GPU object belongs to one device.
export async function indexedTarget(canvas, device, code) {
  const context = canvas.getContext("webgpu");
  const format = navigator.gpu.getPreferredCanvasFormat();
  context.configure({device,format,alphaMode:"opaque"});
  const list = await drawList(device, code, format, 3);
  const target = list.target();
  let mesh, paint, previous;
  return {
    submit(width, height, packet) {
      const {buffer, byteOffset:p} = packet;
      const pass = new Float32Array(buffer,p,24);
      const draws = new Uint32Array(buffer,p+96,48);
      const xyz = new Float32Array(buffer,p+336,18);
      const indices = new Uint32Array(buffer,p+408,24);
      const colors = [0,1,2].map(i => new Float32Array(buffer,p+288+16*i,4));
      if (!mesh || indices.some((v,i) => previous[i] !== v)) {
        mesh?.close();
        mesh = list.mesh(xyz,indices);
        previous = indices.slice();
      } else mesh.update(xyz);
      if (paint) paint.forEach((m,i) => m.update(colors[i]));
      else paint = colors.map(c => list.material(c));
      target.resize(width,height);
      const encoder = device.createCommandEncoder();
      list.encode(encoder,target,context.getCurrentTexture().createView(),pass,draws,[mesh],paint);
      device.queue.submit([encoder.finish()]);
    },
    close() {
      context.unconfigure();
      list.close();
      // A released handle must reject writes, even before the next device exists.
      if (mesh) {
        try { mesh.update(new Float32Array(18)); }
        catch (error) { if (error.message === "Closed draw context") return; throw error; }
        throw Error("Stale mesh accepted");
      }
    }
  };
}
