// Accelerate the production adapter and worklet in one Node process. Only
// the Web Audio clock, node and ports are simulated. No audio file is kept.
import assert from "node:assert/strict";
import { memoryUsage, resourceUsage } from "node:process";
import { openStream } from "../../backends/audio-web/output.mjs";

let Processor, node;
globalThis.registerProcessor = (name, impl) => {
  assert.equal(name, "bloodsport-stereo-queue");
  Processor = impl;
};
globalThis.AudioWorkletProcessor = class {
  constructor() {
    this.port = {
      postMessage(data) { node.port.onmessage({ data }); },
      close() { this.closed = true; },
    };
  }
};
globalThis.AudioWorkletNode = class {
  constructor(context, name, options) {
    assert.equal(name, "bloodsport-stereo-queue");
    node = this;
    const processor = this.processor = new Processor(options);
    this.port = {
      postMessage(data, transfer = []) {
        processor.port.onmessage({ data: structuredClone(data, { transfer }) });
      },
      close() { this.closed = true; },
    };
  }
  connect() { this.connected = true; }
  disconnect() { this.connected = false; }
};
const ctx = Object.assign(new EventTarget(), {
  sampleRate: 48000,
  state: "running",
  audioWorklet: { addModule: url => import(url) },
});
const samples = new Float32Array(1024);
const left = new Float32Array(128), right = new Float32Array(128);
const outputs = [[left, right]];
const queue = await openStream(ctx, 512);
globalThis.currentFrame = 0;
assert(queue.start(0));
const ring = node.processor.ring;
assert.equal(ring.byteLength, 4096);
function footprint() {
  global.gc();
  const { heapUsed, arrayBuffers } = memoryUsage();
  return { heapUsed, arrayBuffers };
}
let baseline, rejected = 0, missing = 0, delivered = 0;
const start = performance.now();
// Each group of four render quanta consumes one block. Omit exactly one
// block per four simulated seconds. Compare every channel, including silent gaps.
for (let block = 0; block < 168750; ++block) {
  if (block === 1024) baseline = footprint();
  const gap = block % 375 === 187;
  const amplitude = (block % 31 + 1) / 32;
  if (!gap) {
    for (let i = 0; i < 512; ++i) {
      samples[2*i] = amplitude;
      samples[2*i+1] = -i/512;
    }
    assert(queue.push(samples));
    samples.fill(0);
    assert(!queue.push(samples));
    ++rejected;
    delivered += 512;
  } else missing += 512;
  for (let q = 0; q < 4; ++q) {
    left.fill(0);
    right.fill(0);
    assert(node.processor.process([], outputs));
    for (let i = 0; i < 128; ++i) {
      if (left[i] !== (gap ? 0 : amplitude) || right[i] !== (gap ? 0 : -(128*q+i)/512))
        throw Error("PCM mismatch at " + (currentFrame+i));
    }
    globalThis.currentFrame += 128;
  }
  if (gap) {
    assert(await queue.sync());
    assert.equal(queue.stats().underruns, missing);
  }
  assert.equal(queue.refill(512, 512), 1);
  assert.equal(node.processor.ring, ring);
}
assert.equal(currentFrame, 48000*1800);
assert.equal(rejected, 168300);
assert.equal(missing, 230400);
assert.deepEqual(queue.stats(), {
  state: "started", consumed: delivered, underruns: missing, discarded: 0, pending: 0, available: 512,
});
assert.deepEqual(queue.health(), {
  gaps:450, resumed:450, cancelled:0, openGapFrames:0,
  lastDiscardAt:null,lastDiscardFrames:0,
  emptyQuanta:450*4,partialQuanta:0,firstGapAt:187*512,lastGapAt:(449*374+187)*512,
  longestGapFrames:512, longestGapMs:512*(1000/48000),
  queuedMs:0, peakQueuedMs:512*(1000/48000),
});
// A late last block may end within a quantum. Exclude only the trailing silence.
assert(queue.push(samples));
const room = queue.waitForRoom(512,128,500);
assert(!await queue.waitForRoom(512,128,500));
assert(node.processor.process([], outputs));
assert(await room);
assert(!await queue.waitForRoom(512,512,1));
const cancelled = queue.waitForRoom(512,512,500);
assert(await queue.reset() && !await cancelled);
assert.equal(queue.health().lastDiscardAt,delivered+128);
assert.equal(queue.health().lastDiscardFrames,384);
assert(queue.start(currentFrame/48000));
assert(node.processor.process([], outputs));
assert(queue.push(new Float32Array(34),true));
assert(!queue.push(new Float32Array(2)));
for (let i=0; i<3; i++) assert(node.processor.process([],outputs));
assert(await queue.sync());
assert.equal(queue.stats().underruns,missing+128);
assert.equal(queue.stats().consumed,delivered+128+17);
assert.equal(queue.health().resumed,451);
// Sync reports partial progress without splitting a continuing dropout.
assert(await queue.reset() && queue.start(currentFrame/48000));
assert(queue.push(new Float32Array(34)));
for (let i=0; i<6; i++) {
  assert(node.processor.process([],outputs));
  assert(await queue.sync());
  const h=queue.health();
  assert.equal(h.gaps,452);
  assert.equal(h.openGapFrames,(i+1)*128-17);
}
assert.equal(queue.health().longestGapFrames,751);
assert.equal(queue.health().emptyQuanta,1806);
assert.equal(queue.health().partialQuanta,1);
assert.equal(queue.health().lastGapAt,delivered+128+17+17);
assert(await queue.reset() && queue.push(samples));
assert.equal(queue.health().openGapFrames,0);
assert.equal(queue.health().cancelled,1);
assert.equal(queue.health().lastDiscardAt,delivered+128);
assert.equal(queue.health().lastDiscardFrames,384);
assert.equal(queue.health().resumed,451);
assert.equal(queue.health().queuedMs,512*(1000/48000));
const closing = queue.waitForRoom(512,512,500);
assert(queue.close() && !queue.close() && !queue.push(samples));
assert(!await closing);
assert(!node.processor.process([], outputs));
assert(node.port.closed && node.processor.port.closed && !node.connected);
assert.equal(node.port.onmessage, null);
assert.equal(await queue.sync(), false);
const end = footprint();
assert(end.heapUsed - baseline.heapUsed < 4*1024*1024);
assert(end.arrayBuffers - baseline.arrayBuffers < 1024*1024);
console.log({ frames: currentFrame, delivered, missing, rejected, ms: performance.now()-start,
              baseline, end, peakKiB: resourceUsage().maxRSS });

// Hold acknowledgments after the first 512 frames. The producer then
// wakes at frame 2048 and gets no more CPU for the next 1024 frames.
async function delayed(maxExtra) {
  currentFrame=0;
  ctx.currentTime=0;
  const stream=await openStream(ctx,3072);
  for(let i=0;i<4;i++)assert(stream.push(samples));
  assert(stream.start(0));
  const pump=count=>{
    for(let i=0;i<count;i++){
      assert(node.processor.process([],outputs));
      currentFrame+=128;
      ctx.currentTime=currentFrame/48000;
    }
  };
  pump(4);
  const held=[],send=node.processor.port.postMessage;
  node.processor.port.postMessage=data=>held.push(data);
  pump(12);
  assert.equal(stream.stats().pending,1536);
  assert.equal(stream.refill(2048,512,-1),"invalid");
  assert.equal(stream.refill(2048,512,3073),"invalid");
  assert.equal(stream.refill(2048,512),1);
  assert.equal(stream.refill(2048,512,512),2);
  assert.equal(stream.refill(2048,512,3072),3);
  const blocks=stream.refill(2048,512,maxExtra);
  for(let i=0;i<blocks;i++)assert(stream.push(samples));
  assert.equal(stream.refill(2048,512,maxExtra),0);
  pump(8);
  node.processor.port.postMessage=send;
  held.forEach(send);
  assert(await stream.sync());
  const result=stream.stats();
  assert.equal(result.consumed+result.pending,2048+blocks*512);
  assert(stream.health().peakQueuedMs<=3072*1000/48000);
  assert(await stream.reset());
  assert.equal(stream.refill(2048,512,1024),4);
  stream.close();
  return result.underruns;
}
assert.equal(await delayed(0),512);
assert.equal(await delayed(1024),0);
console.log("Delayed acknowledgments: 512 silent frames at target, 0 with 1024 frames of headroom");
