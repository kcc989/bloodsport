import {drawList} from "./list.js";

// One render instance owns its clock and draw records. A suspended transport
// always has a different WASM instance. Publish only a completed GPU mesh.
export async function preview(module) {
  const adapter = await navigator.gpu?.requestAdapter();
  if (!adapter) return null;
  const canvas = document.querySelector("canvas");
  const label = document.querySelector("#preview");
  const replay = document.querySelector("#replay");
  const {exports:app} = await WebAssembly.instantiate(module,{env:{bs_local_pull:()=>-1n}});
  app.__wasm_call_ctors?.();
  const ptr = app.blood_alloc(176,16) >>> 0;
  if (!ptr) throw Error("Frame allocation failed");
  const device = await adapter.requestDevice();
  const context = canvas.getContext("webgpu");
  let list, mesh, material, request, closed = false, count = 0, epoch, frames = 0;
  function close(message) {
    if (closed) return;
    closed = true;
    cancelAnimationFrame(request);
    list?.close();
    context?.unconfigure();
    device.destroy();
    app.blood_free(ptr,176);
    replay.hidden = canvas.hidden = true;
    label.textContent = message;
  }
  try {
    const format = navigator.gpu.getPreferredCanvasFormat();
    context.configure({device,format});
    list = await drawList(device,await (await fetch("./list.wgsl")).text(),format,1);
    const target = list.target();
    target.resize(canvas.width,canvas.height);
    function frame(now) {
      if (closed) return;
      epoch ??= now;
      const elapsed = BigInt(Math.round((now-epoch)*1e6));
      const tick = app.bs_local_frame(elapsed,canvas.width,canvas.height,count,ptr,1,ptr+96,1,ptr+160,1);
      const memory = app.memory.buffer;
      material ??= list.material(new Float32Array(memory,ptr+160,4));
      const encoder = device.createCommandEncoder();
      list.encode(encoder,target,context.getCurrentTexture().createView(),
        new Float32Array(memory,ptr,24),new Uint32Array(memory,ptr+96,16),[mesh],[material]);
      device.queue.submit([encoder.finish()]);
      canvas.dataset.tick = tick;
      canvas.dataset.frames = ++frames;
      request = requestAnimationFrame(frame);
    }
    replay.onclick = () => { epoch = undefined; };
    device.lost.then(() => close("Device lost. Reload to restore the preview."));
    device.addEventListener("uncapturederror", () => close("WebGPU error. Preview stopped."));
    addEventListener("pagehide", () => close("Preview stopped."), {once:true});
    label.textContent = "WebGPU available · Load to preview the pose at 1 s.";
    return {
      get active() { return !closed; },
      publish(xyz,indices) {
        if (closed) return;
        const next = list.mesh(xyz,indices);
        mesh?.close();
        mesh = next;
        count = indices.length;
        canvas.hidden = replay.hidden = false;
        label.textContent = "Pose at 1 s · Six-second orbit · 60 Hz timeline";
        if (!request) request = requestAnimationFrame(frame);
      }
    };
  } catch (error) { close("WebGPU unavailable"); throw error; }
}
