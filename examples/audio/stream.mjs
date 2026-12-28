import { decodeStereo16 } from "./pcm16.mjs";
import { capabilities, observeDevice, openStream, openWorkerStream, bindProducer, selectDevice } from "./output.mjs";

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
    await chunked(api);
    return { overlapMeanUs: meanUs, spatialMaxError: await playback(api) };
  } finally {
    stream.close();
    api.blood_free(ptr, 64);
  }
}

// Suspend on a quantum boundary with part of a block still in the ring.
async function workerSeek() {
  const ctx = new OfflineAudioContext(2, 1024, 48000);
  const owner = await openWorkerStream(ctx, 1024);
  const code = `
    import {bindProducer} from "${new URL("./output.mjs",import.meta.url)}";
    let stream;
    self.onmessage = async ({data}) => {
      if (data === "seek") {
        if (!await stream.reset() || stream.stats().discarded !== 640)
          throw Error("unexpected discard");
        if (!stream.push(new Float32Array(1280).fill(-.25), true))
          throw Error("replacement refused");
      } else {
        stream = bindProducer(data);
        if (!stream.push(new Float32Array(2048).fill(.5), true))
          throw Error("initial push refused");
      }
      postMessage(stream.start() && await stream.sync());
    };`;
  const url = URL.createObjectURL(new Blob([code], {type:"text/javascript"}));
  const worker = new Worker(url, {type:"module"});
  const command = (data, transfer = []) => new Promise((resolve, reject) => {
    worker.onerror = e => reject(Error(e.message));
    worker.onmessage = e => resolve(e.data);
    worker.postMessage(data, transfer);
  });
  try {
    const {endpoint} = owner;
    check(await command(endpoint, [endpoint.port, endpoint.control]), "worker start");
    const suspended = ctx.suspend(384 / 48000);
    const render = ctx.startRendering();
    await suspended;
    check(await command("seek"), "worker restart");
    await ctx.resume();
    const output = await render;
    for (let channel = 0; channel < 2; channel++)
      check(output.getChannelData(channel).every((v,i) => v === (i < 384 ? .5 : -.25)),
        "worker stale frames after seek");
  } finally {
    worker.terminate();
    owner.close();
    URL.revokeObjectURL(url);
  }
}

async function contextCues() {
  const ctx = new OfflineAudioContext(2, 768, 48000);
  const owner = await openWorkerStream(ctx, 256, ctx.destination, 6);
  const stream = bindProducer(owner.endpoint);
  const pulse = Float32Array.of(.25,-.25);
  const schedule = (id,generation,frame,samples=pulse,late="next",clock="context") =>
    owner.transient({id,generation,frame,samples,late,clock});
  try {
    check(schedule(0,1,0,pulse,"next","wall") === "invalid", "unsupported clock");
    // Start source PCM partway through the quantum. Both clocks must sum
    // before clipping, even if a context clip begins before source time zero.
    const spanning = schedule(1,1,31,new Float32Array(640).fill(.75));
    const aligned = schedule(2,1,0,Float32Array.of(-.5,-.75),"next","source");
    const queued = schedule(3,1,400);
    check(schedule(3,1,0,pulse,"drop","source") === "duplicate", "shared IDs");
    check((await schedule(4,2,100)).status === "stale", "future generation");
    check(stream.push(new Float32Array(128).fill(.5)) && stream.start(33/48000) &&
      await stream.sync(), "clock prime");
    const pause = ctx.suspend(256/48000);
    const render = ctx.startRendering();
    await pause;
    const hit = await aligned;
    check(hit.applied===0 && hit.renderFrame===33, "clock alignment");
    check(await stream.reset(), "reset while starved");
    const partial = await spanning;
    check(partial.status==="cancelled" && partial.renderFrame===31 && partial.played===225,
      "cancel context tail");
    check((await queued).status==="cancelled" && stream.stats().underruns===159,
      "independent starvation accounting");
    check((await schedule(5,1,400)).status==="stale", "old epoch after restart");
    const dropped = await schedule(6,2,255,pulse,"drop");
    check(dropped.status==="dropped" && dropped.played===0 && dropped.received===256 &&
      dropped.renderFrame===null, "late context drop");
    const immediate = schedule(7,2,1);
    const boundary = schedule(8,2,256);
    const tail = schedule(9,2,619);
    check((await schedule(10,1,0)).status==="stale", "restart fence");
    check(stream.push(new Float32Array(128).fill(-.125),true) &&
      stream.start(300/48000) && await stream.sync(), "delayed restart");
    await ctx.resume();
    const output = await render;
    const late = await immediate;
    check(late.status==="late" && late.applied===256 && late.renderFrame===256 &&
      (await boundary).status==="exact" && (await tail).renderFrame===619,
      "clock persists across reset and final drain");
    for (let channel=0;channel<2;++channel) {
      const data=output.getChannelData(channel);
      for (let i=0;i<768;i++) {
        let expected = i>=31 && i<256 ? .75 : 0;
        if (i>=33 && i<97) expected=1;
        if (i===33) expected=channel===0 ? .75 : .5;
        if (i===256) expected=channel===0 ? .5 : -.5;
        if (i>=300 && i<364) expected=-.125;
        if (i===619) expected=channel===0 ? .25 : -.25;
        check(data[i]===expected, "clock mix at "+i);
      }
    }
  } finally { owner.close(); stream.close(); }
}

async function transientLane() {
  const ctx = new OfflineAudioContext(2, 512, 48000);
  let rejected = false;
  try { await openWorkerStream(ctx, 512, ctx.destination, 17); }
  catch (e) { rejected = e instanceof RangeError; }
  check(rejected, "slot bound");
  const owner = await openWorkerStream(ctx, 512, ctx.destination, 4);
  const stream = bindProducer(owner.endpoint);
  const cue = (id, generation, frame, samples, late = "next") =>
    owner.transient({id, generation, frame, samples, late});
  const pulse = Float32Array.of(1,-1);
  try {
    check(cue(0,1,0,new Float32Array(8194)) === "invalid", "clip length bound");
    check(cue(0,1,0,Float32Array.of(NaN,0)) === "invalid", "invalid clip");
    const clip = new Float32Array(512).fill(.5);
    const a = cue(1,1,120,clip);
    clip.fill(-.125);
    const b = cue(2,1,120,clip);
    const c = cue(3,1,122,pulse);
    check(cue(3,1,122,pulse) === "duplicate", "duplicate admission");
    // A rejected epoch on the same port fences the earlier scheduled clips.
    const stale = cue(4,2,0,pulse);
    check(cue(5,1,0,pulse) === "full" && cue(5,1,0,pulse) === "duplicate", "in-flight bound");
    check((await stale).status === "stale", "future epoch");
    check(stream.push(new Float32Array(1024).fill(.75)) && stream.start() &&
      await stream.sync(), "prime lane");
    const suspend = ctx.suspend(256 / 48000);
    const render = ctx.startRendering();
    await suspend;
    check(await stream.reset(), "cancel active cues");
    for (const event of await Promise.all([a,b])) {
      check(event.status === "cancelled" && event.played === 136 &&
        event.applied === 120, "split clip cancelled");
    }
    check((await c).status === "exact", "overlap");
    check((await cue(6,1,0,pulse)).status === "stale", "previous epoch");
    const tail = cue(7,2,254,new Float32Array(8).fill(-1));
    const future = cue(8,2,300,pulse);
    const offset = cue(9,2,17,pulse);
    check((await cue(10,1,0,pulse)).status === "stale", "restart fence");
    check(stream.push(new Float32Array(512).fill(-.25), true) &&
      stream.start() && await stream.sync(), "restart lane");
    await ctx.resume();
    const output = await render;
    const partial = await tail;
    check(partial.status === "ended" && partial.played === 2 &&
      (await future).played === 0 && (await offset).applied === 17, "finite tail");
    for (let channel=0; channel<2; ++channel) {
      const data = output.getChannelData(channel);
      for (let i=0; i<512; ++i) {
        let expected = i<120 ? .75 : i<256 ? 1 : i<510 ? -.25 : -1;
        // .75 + .5 - .125 - 1 = .125. Early clamping would give -.125.
        if (i===122 && channel===1) expected = .125;
        if (i===273) expected = channel===0 ? .75 : -1;
        check(data[i] === expected, "mixed channel "+channel+" frame "+i);
      }
    }
  } finally { owner.close(); stream.close(); }
}

async function lifecycle() {
  const ctx = new AudioContext({ sampleRate: 48000, sinkId: {type:"none"} });
  try {
    for (const stopContext of [false, true]) {
      const owner = await openWorkerStream(ctx, 128, ctx.destination, stopContext ? 1 : 0);
      const request = {id:1, generation:1, frame:128, late:"next", samples:Float32Array.of(.25,-.25)};
      const ticket = owner.transient(request);
      check(stopContext ? ticket instanceof Promise : ticket==="disabled", "optional lane");
      check(owner.transient(request)==="duplicate", "one route per ID");
      const stream = bindProducer(owner.endpoint);
      let refused = false;
      try { bindProducer(owner.endpoint); } catch (e) { refused = e instanceof TypeError; }
      check(refused, "duplicate producer");
      const block = new Float32Array(256);
      check(stream.push(block) && !stream.push(block), "worker capacity");
      const synced = stream.sync();
      check(!await stream.sync() && await synced, "bounded worker sync");
      const wait = stream.waitForRoom(128, 128, 3000);
      if (stopContext) await ctx.close();
      else check(owner.close(), "owner close");
      check(!await wait && stream.stats().state === "closed", "cancel pending worker");
      if (stopContext) check((await ticket).status==="unconfirmed", "teardown receipt");
      check(owner.transient({...request,id:2})==="closed", "closed lane");
      check(!stream.push(block) && !owner.close() && !stream.close(), "stale worker");
    }
  } finally {
    if (ctx.state !== "closed") await ctx.close();
  }
}

export async function testStream() {
  await contextCues();
  await transientLane();
  await workerSeek();
  await lifecycle();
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
  for(const cap of [-1, 1.5, 4097]){
    let rejected=false;
    try{await openStream(ctx,1024,ctx.destination,cap)}catch(e){rejected=e instanceof RangeError}
    check(rejected,"invalid trace bound");
  }
  const stream = await openStream(ctx, 1024, ctx.destination, 2);
  const block = new Float32Array(1024);
  block[0] = 0.75;
  block[1] = -0.25;
  check(!stream.push(Float32Array.of(1)) && !stream.push(Float32Array.of(NaN, 0)), "validation");
  check(stream.push(block), "first block");
  block[0] = -0.5;
  check(stream.push(block) && !stream.push(block), "backpressure");
  check(stream.start(33 / 48000) && !stream.start(0), "one start");
  check(await stream.sync(), "first sync");
  const reading=stream.timeline();
  check(await stream.timeline()===null,"overlapping snapshots");
  const queued=await reading;
  check(queued.blocks.length===2 && queued.blocks.every(b=>b.firstFrame===-1),"unplayed timing");
  const suspend = ctx.suspend(2048 / 48000);
  const begin = performance.now();
  const render = ctx.startRendering();
  await suspend;
  check(await stream.sync(), "suspended sync");
  const first = stream.stats();
  check(first.consumed === 1024 && first.underruns === 991, JSON.stringify(first));
  check(stream.health().gaps===1 && stream.health().openGapFrames===991, "one continuous gap");
  const gap=stream.health();
  check(gap.firstGapAt===1024 && gap.lastGapAt===1024 && gap.emptyQuanta===7 &&
    gap.partialQuanta===1, "partial quantum and seven whole misses");
  check(stream.push(block) && stream.push(block), "reserve stale frames");
  const trace=await stream.timeline();
  check(trace.omitted===2 && trace.blocks.length===2 && trace.blocks[0].firstFrame===33 &&
    trace.blocks[1].firstFrame===545 && trace.blocks[1].sourceFrame===512,"timing overflow and offset");
  const reset = stream.reset();
  check(stream.stats().state === "resetting" && !stream.push(block) && !stream.start(0), "reset fence");
  check(stream.refill(512,512)==="resetting" && !await stream.reset(), "no overlapping reset");
  check(await reset && stream.stats().discarded===1024 && stream.stats().pending===0, "discarded accounting");
  check(stream.health().lastDiscardAt===1024 && stream.health().lastDiscardFrames===1024, "discard interval");
  check(stream.health().cancelled===1 && stream.health().resumed===0, "reset during starvation");
  check(stream.stats().consumed===1024 && stream.stats().underruns===991,"preserved counters");
  const cleared=await stream.timeline();
  check(!cleared.blocks.length && !cleared.omitted,"reset timing epoch");
  check(stream.start(2048/48000),"restart");
  block[0] = 0.125;
  check(stream.push(block), "refill");
  check(await stream.sync(), "refill sync");
  const restarted=await stream.timeline();
  check(restarted.blocks.length===1 && restarted.blocks[0].sourceFrame===0 &&
    restarted.blocks[0].ackEnd===-1 && restarted.blocks[0].firstFrame===-1,"restart timestamps");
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
    const retiring = await openStream(live,128,live.destination,1);
    const readPending = retiring.timeline();
    const resetPending = retiring.reset();
    check(retiring.close() && await readPending===null && !await resetPending && !await retiring.reset(), "close during reset");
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
  check(await queue.timeline()===null,"timing disabled");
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

async function chunked(api) {
  // The fixture is a canonical 44-byte-header PCM16 WAV. Production sources
  // supply raw interleaved bytes at the context's rate.
  const raw = new Uint8Array(await (await fetch("./audio.wav")).arrayBuffer(), 44);
  const frames = raw.length/4;
  const ctx = new OfflineAudioContext(2, frames, 48000);
  const queue = await openStream(ctx, frames);
  let freed = 0;
  const bridge = {
    memory: api.memory, blood_alloc: api.blood_alloc, bs_pcm_chunk: api.bs_pcm_chunk,
    bs_pcm_aligned: api.bs_pcm_aligned,
    blood_free(...args) { ++freed; api.blood_free(...args); },
  };
  try {
    let rejected = false;
    try {
      for await (const _ of decodeStereo16(bridge, [raw.subarray(0,7)])) { /* incomplete */ }
    } catch (e) { rejected = e instanceof RangeError; }
    check(rejected && freed === 1, "partial frame cleanup");
    for await (const _ of decodeStereo16(bridge, [raw])) break;
    check(freed === 2, "consumer stop cleanup");
    const source = new ReadableStream({
      start(controller) {
        for (let i = 0; i < raw.length; i += 3071) controller.enqueue(raw.subarray(i, i+3071));
        controller.close();
      },
    });
    for await (const pcm of decodeStereo16(bridge, source)) {
      check(pcm.length <= 1024 && queue.push(pcm), "stream chunk");
    }
    check(freed === 3 && queue.stats().pending === frames, "complete stream");
    check(queue.start(0) && await queue.sync(), "chunk start");
    const rendered = await ctx.startRendering();
    const data = new DataView(raw.buffer, raw.byteOffset, raw.length);
    for (let ch = 0; ch < 2; ++ch) {
      const samples = rendered.getChannelData(ch);
      for (let i = 0; i < frames; ++i)
        check(samples[i] === data.getInt16(i*4 + ch*2, true)/32768, "chunked PCM " + i);
    }
  } finally {
    queue.close();
  }
}
