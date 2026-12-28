// Runs in the AudioWorkletGlobalScope. The producer reserves space before
// posting, so pending messages plus unread frames never exceed capacity.
class StereoQueue extends AudioWorkletProcessor {
  constructor({ processorOptions: { capacity, traceBlocks=0 } }) {
    super();
    this.ring = new Float32Array(capacity * 2);
    // Relative source offsets and absolute render-frame timestamps.
    this.trace = traceBlocks ? new Float64Array(traceBlocks * 3) : null;
    this.accepted = this.next = 0;
    this.head = 0;
    this.used = 0;
    this.startFrame = Infinity;
    this.closed = false;
    this.final = false;
    this.gaps = this.resumed = this.cancelled = 0;
    this.openGap = this.longest = 0;
    this.missed = 0;
    this.traceBase = 0;
    this.delivered = this.emptyQuanta = this.partialQuanta = 0;
    this.firstGapAt = this.lastGapAt = null;
    this.input = this.port;
    this.port.onmessage = ({ data }) => {
      if (data?.producer && this.input === this.port) {
        this.input = data.producer;
        this.input.onmessage = this.port.onmessage;
        return;
      }
      if (this.closed) return;
      if (data === null) {
        this.closed = true;
        if (this.input !== this.port) {
          this.input.postMessage(null);
          this.input.close();
          this.port.postMessage(null);
        }
        this.port.close();
      } else if (data === "reset") {
        // Earlier consumption reports are ordered before this acknowledgement.
        this.head = this.used = 0;
        this.accepted = this.next = 0;
        this.traceBase = this.delivered;
        this.final = false;
        this.startFrame = Infinity;
        if (this.openGap) ++this.cancelled;
        this.openGap = 0;
        this.report(0);
        this.input.postMessage("reset");
      } else if (data === "timeline" && this.trace) {
        this.input.postMessage({timeline:this.trace, accepted:this.accepted, base:this.traceBase});
      } else if (data === "sync") {
        this.report(0);
        this.input.postMessage("sync");
      } else if (typeof data === "number") {
        this.startFrame = data;
      } else {
        const samples = data.last ?? data;
        if (!(samples instanceof Float32Array) || samples.length % 2 ||
            samples.length > this.ring.length - this.used) throw new RangeError("Invalid PCM block");
        if (data.last) this.final = true;
        if (this.trace) {
          const at = 3 * this.accepted++;
          if (at < this.trace.length) {
            this.trace[at] = this.delivered + this.used / 2;
            this.trace[at + 1] = currentFrame;
            this.trace[at + 2] = -1;
          }
        }
        let tail = (this.head + this.used) % this.ring.length;
        for (let i = 0; i < samples.length; ++i) {
          this.ring[tail] = samples[i];
          tail = (tail + 1) % this.ring.length;
        }
        this.used += samples.length;
      }
    };
  }

  report(count, end = -1) {
    this.input.postMessage([count, this.missed, this.gaps, this.resumed,
      this.cancelled, this.openGap, this.longest, this.emptyQuanta, this.partialQuanta,
      this.firstGapAt, this.lastGapAt, end]);
    this.missed = 0;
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
    if (count && this.openGap) {
      ++this.resumed;
      this.openGap = 0;
    }
    const tail = this.final ? 0 : left.length - first - count;
    if (this.trace && count) {
      while (this.next < this.accepted && 3 * this.next < this.trace.length) {
        const at = 3 * this.next;
        const offset = this.trace[at] - this.delivered;
        if (offset >= count) break;
        this.trace[at + 2] = currentFrame + first + offset;
        ++this.next;
      }
    }
    this.delivered += count;
    if (tail) {
      if (count || first) ++this.partialQuanta;
      else ++this.emptyQuanta;
      if (!this.openGap) {
        ++this.gaps;
        this.firstGapAt ??= this.delivered;
        this.lastGapAt = this.delivered;
      }
      this.openGap += tail;
      this.longest = Math.max(this.longest, this.openGap);
      this.missed += tail;
    }
    // An empty queue must not keep filling the UI thread's message queue.
    if (count) this.report(count, currentFrame + first + count);
    return true;
  }
}
registerProcessor("bloodsport-stereo-queue", StereoQueue);
