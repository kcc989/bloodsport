import { capabilities, observeDevice, openStream, selectDevice } from "./output.mjs";

function check(ok, label) {
  if (!ok) throw new Error(label);
}

async function voices() {
  const { instance } = await WebAssembly.instantiateStreaming(fetch("./voices.wasm"));
  const api = instance.exports;
  api.__wasm_call_ctors?.();
  const ptr = api.blood_alloc(64, 16) >>> 0;
  check(ptr, "voice buffer");
  const ctx = new OfflineAudioContext(2, 128, 48000);
  const stream = await openStream(ctx, 12);
  try {
    const begin = performance.now();
    for (let i = 0; i < 1000; ++i)
      check(api.bs_voice_overlap(ptr, 16), "overlap");
    const meanUs = performance.now() - begin;
    check(stream.push(new Float32Array(api.memory.buffer, ptr, 16)), "voice submission");
    check(api.bs_voice_spatial(ptr, 8), "spatial balance");
    check(stream.push(new Float32Array(api.memory.buffer, ptr, 8)), "spatial submission");
    check(stream.start(0) && await stream.sync(), "voice start");
    const output = await ctx.startRendering();
    const expected = [0.25, 0.25, 0.5, 0.4375, 0.375, 0.0625, 0.125, 0];
    for (let i = 0; i < 128; ++i) {
      if (i >= 8 && i < 12) {
        const reference = [0.35355, -0.17496, 0.33952, -0.17678, 0.33952, -0.04419, 0.46212, -0.28911];
        for (let ch = 0; ch < 2; ++ch)
          check(Math.abs(output.getChannelData(ch)[i] - reference[2*(i-8)+ch]) < 0.0001,
                "routed spatial frame " + i);
        continue;
      }
      const value = expected[i] ?? 0;
      check(output.getChannelData(0)[i] === value && output.getChannelData(1)[i] === -0.5 * value,
            "voice output frame " + i);
    }
    return { overlapMeanUs: meanUs, spatialMaxError: await playback(api) };
  } finally {
    stream.close();
    api.blood_free(ptr, 64);
  }
}

export async function testStream() {
  const { overlapMeanUs, spatialMaxError } = await voices();
  const missing = new DOMException("Unavailable output", "NotFoundError");
  const unavailable = { setSinkId: async () => { throw missing; } };
  let failed = false;
  try { await selectDevice(unavailable, "missing"); }
  catch (error) { failed = error === missing; }
  check(failed, "selection failure swallowed");
  const ctx = new OfflineAudioContext(2, 4096, 48000);
  check(capabilities(ctx).streaming, "AudioWorklet missing");
  check(await selectDevice(ctx, "") === "unsupported", "offline selection");
  const stream = await openStream(ctx, 1024);
  const block = new Float32Array(1024);
  block[0] = 0.75;
  block[1] = -0.25;
  check(!stream.push(Float32Array.of(1)) && !stream.push(Float32Array.of(NaN, 0)), "validation");
  check(stream.push(block), "first block");
  block[0] = -0.5;
  check(stream.push(block) && !stream.push(block), "backpressure");
  check(stream.start(33 / 48000) && !stream.start(0), "one start");
  check(await stream.sync(), "first sync");
  const suspend = ctx.suspend(2048 / 48000);
  const begin = performance.now();
  const render = ctx.startRendering();
  await suspend;
  check(await stream.sync(), "suspended sync");
  const first = stream.stats();
  check(first.consumed === 1024 && first.underruns === 991, JSON.stringify(first));
  block[0] = 0.125;
  check(stream.push(block), "refill");
  check(await stream.sync(), "refill sync");
  await ctx.resume();
  const buffer = await render;
  const elapsed = performance.now() - begin;
  const left = buffer.getChannelData(0), right = buffer.getChannelData(1);
  for (let i = 0; i < left.length; ++i) {
    const expected = i === 33 ? 0.75 : i === 545 ? -0.5 : i === 2048 ? 0.125 : 0;
    check(left[i] === expected && right[i] === (expected ? -0.25 : 0), "frame " + i);
  }
  stream.close();
  check(!stream.push(block) && !stream.close(), "closed stream");

  // A live, silent sink exercises async context control without a physical speaker.
  const live = new AudioContext({ sampleRate: 48000, sinkId: { type: "none" } });
  try {
    const changes = [];
    const off = observeDevice(live, (_, type) => changes.push(type));
    const selection = await selectDevice(live, { type: "none" });
    check(selection === (capabilities(live).deviceSelection ? "selected" : "unsupported"), "selection");
    await live.resume();
    const realtime = await pump(live);
    await live.suspend();
    for (let i = 0; i < 100 && !changes.includes("statechange"); ++i)
      await new Promise(resolve => setTimeout(resolve, 5));
    check(changes.includes("statechange"), "state event");
    off();
    const count = changes.length;
    live.dispatchEvent(new Event("sinkchange"));
    check(count === changes.length, "unsubscribe");
    await live.close();
    check(await selectDevice(live, "") === "closed", "closed selection");
    return { elapsed, first, selection, overlapMeanUs, spatialMaxError, realtime };
  } finally {
    if (live.state !== "closed") await live.close();
  }
}

// Run a bounded producer against Chromium's live silent sink. Count acknowledged
// frames independently of the offline sample-by-sample assertion above.
async function pump(live) {
  const queue = await openStream(live, 2048);
  try {
    const pcm = new Float32Array(1024);
    check(queue.refill(2048, 0) === "invalid" && queue.refill(2049, 1) === "invalid", "limits");
    check(queue.refill(1000, 512) === 1 && queue.refill(2048, 512) === 4, "priming");
    let blocks = 0;
    const started = performance.now();
    while (blocks < 32 || queue.stats().pending > 0) {
      check(performance.now() - started < 5000, "live queue timeout");
      const count = queue.refill(2048, 512);
      check(typeof count === "number", "device state " + count);
      for (let i = 0; i < count && blocks < 32; ++i) {
        pcm[blocks % 2] = 0;
        pcm[1 - blocks % 2] = blocks < 16 ? 0.1772 : 0.0886;
        check(queue.push(pcm), "live submission");
        blocks++;
      }
      if (queue.stats().state === "ready") {
        check(queue.refill(2048, 512) === 0 && queue.start(live.currentTime), "live start");
      }
      await new Promise(resolve => setTimeout(resolve, 2));
    }
    const stats = queue.stats();
    check(stats.consumed === 16384 && stats.available === 2048, "live drain");
    return { ms: performance.now() - started, frames: stats.consumed, rate: live.sampleRate,
             missed: stats.underruns };
  } finally {
    queue.close();
    check(queue.refill(2048, 512) === "closed", "closed refill");
  }
}

async function playback(api) {
  const native = new DataView(await (await fetch("./spatial.wav")).arrayBuffer());
  const ctx = new OfflineAudioContext(2, 4096, 48000);
  const queue = await openStream(ctx, 4096);
  const ptr = api.blood_alloc(32768, 16);
  try {
    check(ptr && api.bs_spatial_app(ptr, 8192), "spatial scene render");
    const samples = new Float32Array(api.memory.buffer, ptr, 8192);
    for (let i = 0; i < 8192; i += 1024)
      check(queue.push(samples.subarray(i, i+1024)), "bus output");
    check(queue.start(0) && await queue.sync(), "scene start");
    const output = await ctx.startRendering();
    let max = 0;
    for (let ch = 0; ch < 2; ++ch) {
      const pcm = output.getChannelData(ch);
      for (let i = 0; i < 4096; ++i) {
        const reference = native.getFloat32(44 + 4*(2*i+ch), true);
        max = Math.max(max, Math.abs(pcm[i]-reference));
      }
    }
    check(max < 0.000002, "native/wasm spatial PCM " + max);
    return max;
  } finally {
    queue.close();
    api.blood_free(ptr, 32768);
  }
}
