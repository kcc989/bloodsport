// The caller supplies and owns the Web Audio context, destination and clock.
export function capabilities(context) {
  return Object.freeze({
    sampleRate: context.sampleRate,
    state: context.state,
    scheduledGain: true,
    scheduledStop: true,
    streaming: !!context.audioWorklet && typeof AudioWorkletNode === "function",
    deviceSelection: typeof context.setSinkId === "function",
    sink: context.sinkId ?? null,
    baseLatency: context.baseLatency ?? null,
    outputLatency: context.outputLatency ?? null,
  });
}

// Times are absolute context seconds. Web Audio clamps past events to now.
function time(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) throw new RangeError("Invalid time");
  return seconds;
}

function level(value) {
  if (!Number.isFinite(value) || !Number.isFinite(Math.fround(value)) || value < 0) throw new RangeError("Invalid gain");
  return value;
}

export function play(context, buffer, at, gain = 1, destination = context.destination, pitch = 1) {
  time(at);
  if (!(pitch >= 0.25 && pitch <= 4)) throw new RangeError("Invalid pitch");
  if (!buffer || !Number.isFinite(buffer.duration) || buffer.duration <= 0)
    throw new TypeError("Expected a nonempty AudioBuffer");
  level(gain);
  if (context.state === "closed") throw new Error("Audio context closed");
  const source = context.createBufferSource();
  const bus = context.createGain();
  let ended = false;
  function dispose() {
    ended = true;
    source.onended = null;
    source.disconnect();
    bus.disconnect();
  }
  try {
    source.buffer = buffer;
    source.playbackRate.value = pitch;
    bus.gain.setValueAtTime(gain, at);
    source.connect(bus);
    bus.connect(destination);
    source.onended = dispose;
    source.start(at);
  } catch (error) {
    dispose();
    throw error;
  }
  return Object.freeze({
    get ended() { return ended; },
    setGain(value, when) {
      if (ended) return false;
      bus.gain.setValueAtTime(level(value), time(when));
      return true;
    },
    stop(when) {
      if (ended) return false;
      source.stop(time(when));
      return true;
    },
  });
}

// No enumeration, permission prompt or selection occurs during subscription.
export function observeDevice(context, listener) {
  const devices = globalThis.navigator?.mediaDevices;
  let active = true;
  function update(event) {
    if (active) listener(capabilities(context), event.type);
  }
  context.addEventListener("statechange", update);
  context.addEventListener("sinkchange", update);
  devices?.addEventListener("devicechange", update);
  return () => {
    active = false;
    context.removeEventListener("statechange", update);
    context.removeEventListener("sinkchange", update);
    devices?.removeEventListener("devicechange", update);
  };
}

// Unsupported and closed states are explicit. Permission and device errors
// propagate as the original DOMException so callers decide how to recover.
export async function selectDevice(context, sink) {
  if (context.state === "closed") return "closed";
  if (!capabilities(context).deviceSelection) return "unsupported";
  await context.setSinkId(sink);
  return context.state === "closed" ? "closed" : "selected";
}

const modules = new WeakMap();
async function queueNode(context, capacity, traceBlocks, transientSlots = 0) {
  if (!Number.isInteger(transientSlots) || transientSlots < 0 || transientSlots > 16)
    throw new RangeError("Transient capacity must be 0–16 slots");
  if (!Number.isInteger(traceBlocks) || traceBlocks < 0 || traceBlocks > 4096)
    throw new RangeError("Trace capacity must be 0–4096 blocks");
  if (!Number.isSafeInteger(capacity) || capacity < 1 || capacity > 1048576)
    throw new RangeError("Capacity must be 1–1048576 frames");
  if (!capabilities(context).streaming) throw new Error("AudioWorklet unavailable");
  if (context.state === "closed") throw new Error("Audio context closed");
  if (!modules.has(context)) {
    const url = new URL("./queue-processor.mjs", import.meta.url);
    modules.set(context, context.audioWorklet.addModule(url).catch(error => {
      modules.delete(context);
      throw error;
    }));
  }
  await modules.get(context);
  if (context.state === "closed") throw new Error("Audio context closed");
  return new AudioWorkletNode(context, "bloodsport-stereo-queue", {
    numberOfInputs: 0, numberOfOutputs: 1, outputChannelCount: [2],
    processorOptions: { capacity, traceBlocks, transientSlots },
  });
}

export async function openStream(context, capacity, destination = context.destination, traceBlocks = 0) {
  const node = await queueNode(context, capacity, traceBlocks);
  const stream = producer(node.port, capacity, context.sampleRate, traceBlocks, context, dispose);
  function dispose() {
    context.removeEventListener("statechange", onState);
    node.onprocessorerror = null;
    node.disconnect();
  }
  function onState() { if (context.state === "closed") stream.close(); }
  node.onprocessorerror = stream.fail;
  context.addEventListener("statechange", onState);
  try { node.connect(destination); }
  catch (error) { stream.close(); throw error; }
  return stream.api;
}

// Transfer only the endpoint to the caller's dedicated worker. The page
// retains the graph and can tear it down even if the worker is killed.
export async function openWorkerStream(context, capacity, destination = context.destination, transientSlots = 0) {
  const node = await queueNode(context, capacity, 0, transientSlots);
  const pending = new Map();
  let lastId = -1;
  // The page owns cue IDs. Reserve space before copying or posting PCM.
  function transient({id, generation, frame, late, samples, clock = "source"}) {
    if (closed || context.state === "closed") return "closed";
    if (!Number.isSafeInteger(id) || id < 0 ||
        !Number.isSafeInteger(generation) || generation < 1 ||
        !Number.isSafeInteger(frame) || frame < 0 ||
        (clock !== "source" && clock !== "context") ||
        (late !== "drop" && late !== "next") ||
        !(samples instanceof Float32Array) || !samples.length ||
        samples.length % 2 || samples.length > 8192 ||
        !Number.isSafeInteger(frame + samples.length / 2)) return "invalid";
    if (id <= lastId) return "duplicate";
    lastId = id;
    if (!transientSlots) return "disabled";
    if (pending.size >= transientSlots) return "full";
    const clip = new Float32Array(samples);
    for (const value of clip) if (!(Math.abs(value) <= 1)) return "invalid";
    return new Promise(resolve => {
      pending.set(id, {clock, resolve});
      node.port.postMessage({id, generation, frame, late, clock, clip}, [clip.buffer]);
    });
  }
  const {port1, port2} = new MessageChannel();
  // Cancellation must reach the worker even after the context has stopped.
  const control = new MessageChannel();
  let closed = false;
  function finish(reason) {
    if (closed) return false;
    closed = true;
    for (const [id, {clock, resolve}] of pending) {
      resolve({id, clock, status:"unconfirmed", received:null, applied:null, renderFrame:null, played:null});
    }
    pending.clear();
    control.port1.postMessage(reason);
    control.port1.close();
    context.removeEventListener("statechange", onState);
    node.onprocessorerror = null;
    node.port.onmessage = null;
    node.port.postMessage(null);
    node.port.close();
    node.disconnect();
    return true;
  }
  function close() { return finish("closed"); }
  function onState() { if (context.state === "closed") close(); }
  context.addEventListener("statechange", onState);
  node.onprocessorerror = () => finish("failed");
  node.port.onmessage = ({data}) => {
    if (data === null) { close(); return; }
    pending.get(data.id)?.resolve(data);
    pending.delete(data.id);
  };
  try {
    node.port.postMessage({producer:port1}, [port1]);
    node.connect(destination);
  } catch (error) {
    port2.close();
    control.port2.close();
    close();
    throw error;
  }
  return Object.freeze({endpoint:Object.freeze({port:port2, control:control.port2, capacity, sampleRate:context.sampleRate}), transient, close});
}

const bound = new WeakSet();
export function bindProducer({port, control, capacity, sampleRate}) {
  if (!(port instanceof MessagePort) || !(control instanceof MessagePort) || port === control ||
      bound.has(port) || bound.has(control) ||
      !Number.isSafeInteger(capacity) || capacity < 1 || capacity > 1048576 ||
      !Number.isFinite(sampleRate) || sampleRate <= 0) throw new TypeError("Invalid endpoint");
  bound.add(port);
  bound.add(control);
  const stream = producer(port, capacity, sampleRate, 0, null, () => {
    control.onmessage = null;
    control.close();
  });
  control.onmessage = ({data}) => data === "failed" ? stream.fail() : stream.close();
  return stream.api;
}

function producer(port, capacity, sampleRate, traceBlocks, context, dispose) {
  const waiting = [];
  const stamps = traceBlocks ? new Float64Array(traceBlocks * 7) : null;
  const frame = () => Math.round(context.currentTime * sampleRate);
  let submitted = 0, snapshot = null, ackEnd = -1, ackReceived = -1, ackPending = 0;
  let state = "ready", pending = 0, consumed = 0, underruns = 0, discarded = 0;
  let gaps=0, resumed=0, cancelled=0, openGap=0, longest=0, peak=0;
  let emptyQuanta=0, partialQuanta=0, firstGapAt=null, lastGapAt=null;
  let lastDiscardAt=null, lastDiscardFrames=0;
  let resetting = null, wake = null, final = false;
  function settle(ok) {
    if (!wake) return;
    const {timer, resolve} = wake;
    wake = null;
    clearTimeout(timer);
    resolve(ok);
  }
  function active() { return state === "ready" || state === "started"; }
  function usable() {
    if (context?.state === "closed") finish("closed");
    return active();
  }

  function finish(reason) {
    if (!active() && !resetting) return false;
    state = reason;
    settle(false);
    port.onmessage = null;
    port.postMessage(null);
    port.close();
    dispose();
    pending = 0;
    snapshot?.(null);
    snapshot = null;
    resetting?.(false);
    resetting = null;
    for (const resolve of waiting.splice(0)) resolve(false);
    return true;
  }
  port.onmessage = ({ data }) => {
    if (data === null) { finish("closed"); return; }
    if (data.timeline && snapshot) {
      const blocks = [];
      for (let i = 0; i < Math.min(data.accepted, traceBlocks); ++i) {
        const at = 7 * i;
        blocks.push({
          frames: stamps[at], wallMs: stamps[at+1], enqueueFrame: stamps[at+2],
          postedFrame: stamps[at+3], pendingBefore: stamps[at+4],
          ackEnd: stamps[at+5], ackReceived: stamps[at+6],
          sourceFrame: data.timeline[3*i]-data.base, arrivalFrame: data.timeline[3*i+1],
          firstFrame: data.timeline[3*i+2],
        });
      }
      snapshot({blocks, omitted:data.accepted-blocks.length});
      snapshot = null;
      return;
    }
    if (data === "sync") {
      waiting.shift()?.(true);
      return;
    }
    if (data === "reset") {
      // The reset acknowledgement follows all earlier consumption reports.
      // Count from the first accepted frame, including previous discards.
      if (pending) {
        lastDiscardAt = consumed + discarded;
        lastDiscardFrames = pending;
      }
      discarded += pending;
      submitted = 0;
      ackEnd = ackReceived = -1;
      ackPending = 0;
      pending = 0;
      final = false;
      state = "ready";
      resetting(true);
      resetting = null;
      return;
    }
    const [frames, missed] = data;
    [,,gaps,resumed,cancelled,openGap,longest,emptyQuanta,partialQuanta,firstGapAt,lastGapAt] = data;
    pending -= frames;
    if (frames) {
      ackEnd = data[11];
      ackPending = pending;
      if (stamps) ackReceived = frame();
    }
    consumed += frames;
    underruns += missed;
    if (wake && pending <= wake.limit) settle(true);
  };
  return {close: () => finish("closed"), fail: () => finish("failed"), api: Object.freeze({
    timeline() {
      if (!stamps || snapshot || !usable()) return Promise.resolve(null);
      return new Promise(resolve => {
        snapshot = resolve;
        port.postMessage("timeline");
      });
    },
    reset() {
      if (!usable()) return Promise.resolve(false);
      state = "resetting";
      settle(false);
      return new Promise(resolve => {
        resetting = resolve;
        port.postMessage("reset");
      });
    },
    sync() {
      if (!usable() || (!context && waiting.length)) return Promise.resolve(false);
      return new Promise(resolve => {
        waiting.push(resolve);
        port.postMessage("sync");
      });
    },
    refill(target, block, maxExtraFrames = 0) {
      if (!Number.isSafeInteger(target) || !Number.isSafeInteger(block) ||
          block < 1 || block > target || target > capacity ||
          !Number.isSafeInteger(maxExtraFrames) || maxExtraFrames < 0 || maxExtraFrames > capacity)
        return "invalid";
      if (!usable()) return state;
      // A delayed consumption report can include frames already played.
      // Age is a hint only. Never release reservations or exceed capacity.
      if (context && maxExtraFrames && ackEnd >= 0 && ackPending) {
        const age = Math.max(0, frame() - ackEnd);
        target = Math.min(capacity, target + Math.min(maxExtraFrames, age, ackPending));
      }
      return Math.max(0, Math.floor((target - pending) / block));
    },
    health() {
      usable();
      const ms = 1000 / sampleRate;
      return { gaps, resumed, cancelled, emptyQuanta, partialQuanta, firstGapAt, lastGapAt,
        lastDiscardAt, lastDiscardFrames, openGapFrames: openGap, longestGapFrames: longest,
        longestGapMs: longest * ms, queuedMs: pending * ms, peakQueuedMs: peak * ms };
    },
    stats() {
      usable();
      return { state, consumed, underruns, discarded, pending, available: active() ? capacity - pending : 0 };
    },
    // One producer, one outstanding wait. No polling or per-quantum promises.
    waitForRoom(target, block, timeoutMs) {
      if (!usable() || wake || final || !Number.isSafeInteger(target) ||
          !Number.isSafeInteger(block) || block < 1 || block > target || target > capacity ||
          !Number.isSafeInteger(timeoutMs) || timeoutMs < 1 || timeoutMs > 2147483647)
        return Promise.resolve(false);
      const limit = target - block;
      if (pending <= limit) return Promise.resolve(true);
      return new Promise(resolve => {
        wake = {limit, resolve, timer: setTimeout(() => settle(false), timeoutMs)};
      });
    },
    push(samples, last = false) {
      if (!usable() || final || typeof last !== "boolean" || !(samples instanceof Float32Array) || !samples.length ||
          samples.length % 2 || samples.length / 2 > capacity - pending) return false;
      const copy = new Float32Array(samples);
      for (const value of copy) if (!(Math.abs(value) <= 1)) return false;
      const at = 7 * submitted;
      if (stamps && submitted < traceBlocks) {
        stamps[at] = samples.length / 2;
        stamps[at+1] = performance.now();
        stamps[at+2] = frame();
        stamps[at+4] = pending;
        stamps[at+5] = ackEnd;
        stamps[at+6] = ackReceived;
      }
      port.postMessage(last ? {last: copy} : copy, [copy.buffer]);
      if (stamps && submitted < traceBlocks) {
        stamps[at+3] = frame();
        ++submitted;
      }
      final = last;
      pending += samples.length / 2;
      peak = Math.max(peak, pending);
      return true;
    },
    start(at = context ? undefined : 0) {
      if (!usable() || state !== "ready") return false;
      const frame = Math.round(time(at) * sampleRate);
      if (!Number.isSafeInteger(frame)) throw new RangeError("Invalid frame");
      port.postMessage(frame);
      state = "started";
      return true;
    },
    close() { return finish("closed"); },
  })};
}
