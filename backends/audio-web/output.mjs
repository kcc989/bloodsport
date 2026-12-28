// The caller supplies and owns the Web Audio context, destination and clock.
export function capabilities(context) {
  return Object.freeze({
    sampleRate: context.sampleRate,
    state: context.state,
    scheduledGain: true,
    scheduledStop: true,
    streaming: false,
    deviceSelection: false,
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

export function play(context, buffer, at, gain = 1, destination = context.destination) {
  time(at);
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
