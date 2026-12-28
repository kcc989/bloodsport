import {adapterInfo} from "./host.js";
import {drawList} from "./list.js";

// One render instance owns its clock and draw records. A suspended transport
// always has a different WASM instance. Publish only a completed GPU mesh.
export async function preview(module) {
  const adapter = await navigator.gpu?.requestAdapter();
  if (!adapter) return null;
  const canvas = document.querySelector("canvas");
  const info = adapterInfo(adapter);
  const diagnostics = document.querySelector("#device");
  diagnostics.textContent = "WebGPU · " + (info.timestamps ? "Adapter supports timestamps" : "Adapter timestamps unavailable");
  const label = document.querySelector("#preview");
  const pause = document.querySelector("#pause");
  const seek = document.querySelector("#seek");
  const replay = document.querySelector("#replay");
  const {exports:app} = await WebAssembly.instantiate(module,{env:{bs_local_pull:()=>-1n}});
  app.__wasm_call_ctors?.();
  const batchSize = app.bs_local_batch_size();
  const allocation = 176 + batchSize + 3*4096;
  const ptr = app.blood_alloc(allocation,16) >>> 0;
  if (!ptr) throw Error("Frame allocation failed");
  const batch = ptr + 176, first = batch + batchSize, last = first + 4096, live = last + 4096;
  new Uint8Array(app.memory.buffer,batch,batchSize).fill(0);
  const device = await adapter.requestDevice();
  const context = canvas.getContext("webgpu");
  let list, mesh, material, request, closed = false, count = 0, frames = 0;
  let firstFrame, observing = false, staged;
  const apply = document.querySelector("#apply");
  // One continuation, parked before GPU allocation. A later render callback
  // must submit the current clip before releasing this candidate.
  function awaitFrame(signal,timing) {
    if (closed || staged || signal.aborted || document.hidden) return -8;
    if (!clip) return 1;
    return new Promise(resolve => {
      const start = performance.now(), before = frames;
      let approved = false;
      function finish(code) {
        if (!staged) return;
        staged = undefined;
        clearTimeout(timeout);
        signal.removeEventListener("abort",cancel);
        apply.hidden = true;
        apply.onclick = null;
        timing.holdMs = performance.now()-start;
        timing.heldFrames = frames-before;
        resolve(code);
      }
      const cancel = () => finish(-8);
      const timeout = setTimeout(() => finish(-16),10000);
      staged = {cancel, step() {
        const result = app.bs_local_gate(BigInt(frames-before),
          BigInt(Math.floor((performance.now()-start)*1e6)),approved ? 1 : 0);
        if (result) finish(result);
      }};
      signal.addEventListener("abort",cancel,{once:true});
      apply.onclick = () => { approved = true; };
      apply.hidden = false;
      document.querySelector("output").textContent = "Staged · Apply after frame or cancel";
    });
  }
  let clip, lastTick = -1, previous, elapsed = 0n, playing = true;
  function play(value) {
    previous = undefined;
    playing = value;
    pause.textContent = playing ? "Pause" : "Resume";
  }
  function close(message) {
    if (closed) return;
    closed = true;
    staged?.cancel();
    cancelAnimationFrame(request);
    clip?.close();
    list?.close();
    context?.unconfigure();
    device.destroy();
    app.blood_free(ptr,allocation);
    pause.hidden = seek.hidden = replay.hidden = canvas.hidden = true;
    diagnostics.textContent = "Device closed";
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
      if (playing && !document.hidden && previous !== undefined)
        elapsed += BigInt(Math.round(now*1e6)-Math.round(previous*1e6));
      previous = now;
      const tick = app.bs_local_frame(elapsed,clip.ticks,canvas.width,canvas.height,count,ptr,1,ptr+96,1,ptr+160,1);
      if (tick !== lastTick) {
        const xyz = clip.sample(tick);
        mesh.update(xyz);
        lastTick = tick;
        seek.value = tick;
        canvas.dataset.y = xyz[2560*3+1] ?? "";
        label.textContent = "Frame " + (tick+1) + " of " + clip.ticks + " · " +
          (tick/60).toFixed(2) + " s · 60 Hz clip";
      }
      const memory = app.memory.buffer;
      material ??= list.material(new Float32Array(memory,ptr+160,4));
      const encoder = device.createCommandEncoder();
      list.encode(encoder,target,context.getCurrentTexture().createView(),
        new Float32Array(memory,ptr,24),new Uint32Array(memory,ptr+96,16),[mesh],[material]);
      device.queue.submit([encoder.finish()]);
      if (firstFrame) {
        const revision = canvas.dataset.revision, start = firstFrame;
        canvas.dataset.submitted = JSON.stringify({revision,ms:performance.now()-start});
        if (!observing) {
          observing = true;
          // Diagnostic only. Avoid retaining an unbounded list of observers.
          device.queue.onSubmittedWorkDone().then(() => {
            if (!closed) canvas.dataset.completed = JSON.stringify({revision,ms:performance.now()-start});
          }, () => {}).finally(() => { observing = false; });
        }
        firstFrame = undefined;
      }
      canvas.dataset.tick = tick;
      canvas.dataset.frames = ++frames;
      staged?.step();
      request = requestAnimationFrame(frame);
    }
    replay.onclick = () => { elapsed = 0n; play(true); };
    pause.onclick = () => play(!playing);
    seek.oninput = () => {
      play(false);
      elapsed = (BigInt(seek.value)*1000000000n+59n)/60n;
    };
    document.addEventListener("visibilitychange", () => {
      previous = undefined;
      if (document.hidden) staged?.cancel();
    });
    device.lost.then(() => close("Device lost. Reload to restore the preview."));
    device.addEventListener("uncapturederror", () => close("WebGPU error. Preview stopped."));
    addEventListener("pagehide", () => close("Preview stopped."), {once:true});
    label.textContent = "WebGPU available · Load to play the clip.";
    return {
      awaitFrame,
      get active() { return !closed; },
      begin() { return closed ? 0n : app.bs_local_begin(batch,1); },
      cancel(ticket) { if (!closed) app.bs_local_cancel(batch,1,ticket); },
      same(manifest) {
        if (closed || !clip) return false;
        new Uint8Array(app.memory.buffer,first,manifest.length).set(manifest);
        return app.bs_local_same(batch,1,live,4096,first,manifest.length)===1;
      },
      retain(ticket,manifest,latest) {
        if (closed) return -15;
        const memory = new Uint8Array(app.memory.buffer);
        memory.set(manifest,first);
        memory.set(latest,last);
        return app.bs_local_retain(batch,1,ticket,first,manifest.length,last,latest.length,live,4096);
      },
      publish(nextClip,indices,ticket,manifest,latest,timing) {
        if (closed) return -15;
        const stamp = performance.now();
        const next = list.mesh(nextClip.sample(0),indices);
        timing.upload = performance.now()-stamp;
        const memory = new Uint8Array(app.memory.buffer);
        memory.set(manifest,first);
        memory.set(latest,last);
        const result = app.bs_local_commit(batch,1,ticket,first,manifest.length,last,latest.length,live,4096);
        if (result !== 1) { next.close(); return result; }
        firstFrame = timing.start;
        canvas.dataset.revision = app.bs_local_revision(batch,1).toString();
        document.querySelector("#revision").textContent = "Revision " + canvas.dataset.revision;
        clip?.close();
        clip = nextClip;
        seek.max = clip.ticks-1;
        elapsed = 0n;
        lastTick = -1;
        play(true);
        mesh?.close();
        mesh = next;
        count = indices.length;
        canvas.hidden = replay.hidden = pause.hidden = seek.hidden = false;
        if (!request) request = requestAnimationFrame(frame);
        return 1;
      }
    };
  } catch (error) { close("WebGPU unavailable"); throw error; }
}
