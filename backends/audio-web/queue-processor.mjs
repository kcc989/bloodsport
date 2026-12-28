// Runs in the AudioWorkletGlobalScope. The producer reserves space before
// posting, so pending messages plus unread frames never exceed capacity.
class StereoQueue extends AudioWorkletProcessor {
  constructor({ processorOptions: { capacity } }) {
    super();
    this.ring = new Float32Array(capacity * 2);
    this.head = 0;
    this.used = 0;
    this.startFrame = Infinity;
    this.closed = false;
    this.final = false;
    this.missed = 0;
    this.port.onmessage = ({ data }) => {
      if (data === null) {
        this.closed = true;
        this.port.close();
      } else if (data === "reset") {
        // Earlier consumption reports are ordered before this acknowledgement.
        this.head = this.used = 0;
        this.final = false;
        this.startFrame = Infinity;
        this.port.postMessage([0, this.missed]);
        this.missed = 0;
        this.port.postMessage("reset");
      } else if (data === "sync") {
        this.port.postMessage([0, this.missed]);
        this.missed = 0;
        this.port.postMessage("sync");
      } else if (typeof data === "number") {
        this.startFrame = data;
      } else {
        const samples = data.last ?? data;
        if (data.last) this.final = true;
        let tail = (this.head + this.used) % this.ring.length;
        for (let i = 0; i < samples.length; ++i) {
          this.ring[tail] = samples[i];
          tail = (tail + 1) % this.ring.length;
        }
        this.used += samples.length;
      }
    };
  }

  process(_, outputs) {
    if (this.closed) return false;
    const left = outputs[0][0], right = outputs[0][1];
    const first = Math.max(0, this.startFrame - currentFrame);
    if (first >= left.length) return true;
    const count = Math.min(this.used / 2, left.length - first);
    for (let i = 0; i < count; ++i) {
      left[first+i] = this.ring[this.head];
      right[first+i] = this.ring[this.head+1];
      this.head = (this.head + 2) % this.ring.length;
    }
    this.used -= count * 2;
    // Worklet outputs are initially silent. Report the unfilled tail.
    if (!this.final) this.missed += left.length - first - count;
    // An empty queue must not keep filling the UI thread's message queue.
    if (count) {
      this.port.postMessage([count, this.missed]);
      this.missed = 0;
    }
    return true;
  }
}
registerProcessor("bloodsport-stereo-queue", StereoQueue);
