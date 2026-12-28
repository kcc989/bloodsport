// Runs in the AudioWorkletGlobalScope. The producer reserves space before
// posting, so pending messages plus unread frames never exceed capacity.
class StereoQueue extends AudioWorkletProcessor {
  constructor({ processorOptions: { capacity, traceBlocks=0, transientSlots=0 } }) {
    super();
    this.generation = 1;
    this.slots = transientSlots;
    this.cues = [];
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
      } else if (data.clip) {
        if (!this.slots || this.cues.length >= this.slots) throw new RangeError("Transient overflow");
        data.played = 0;
        data.applied = null;
        data.renderFrame = null;
        const now = data.clock === "context" ? currentFrame : this.delivered - this.traceBase;
        data.received = now;
        if (data.generation !== this.generation) this.receipt(data, "stale");
        else if (data.clock === "source" && this.final && !this.used) this.receipt(data, "ended");
        else if (data.frame < now && data.late === "drop") this.receipt(data, "dropped");
        else this.cues.push(data);
      } else if (data === "reset") {
        this.clearCues("cancelled");
        ++this.generation;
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

  receipt(cue, status) {
    this.port.postMessage({id:cue.id, clock:cue.clock, status, received:cue.received,
      applied:cue.applied, renderFrame:cue.renderFrame, played:cue.played});
  }

  clearCues(status) {
    for (let i = 0; i < this.cues.length; ++i) this.receipt(this.cues[i], status);
    this.cues.length = 0;
  }

  // Source cues see only consumed PCM. Context cues see the full quantum.
  // Preserve submission order across both clocks and clamp the sum once.
  mixCues(left, right, first, count) {
    let kept = 0;
    for (let i = 0; i < this.cues.length; ++i) {
      const cue = this.cues[i];
      const absolute = cue.clock === "context";
      const start = absolute ? currentFrame : this.delivered - this.traceBase;
      const offset = absolute ? 0 : first;
      const span = absolute ? left.length : count;
      const relative = Math.max(0, cue.frame - start);
      if (relative < span) {
        if (!cue.played && cue.frame < start && cue.late === "drop") {
          this.receipt(cue, "dropped");
          continue;
        }
        let j = offset + relative;
        cue.applied ??= start + relative;
        cue.renderFrame ??= currentFrame + j;
        while (j < offset + span && 2 * cue.played < cue.clip.length) {
          left[j] += cue.clip[2*cue.played];
          right[j] += cue.clip[2*cue.played+1];
          ++cue.played;
          ++j;
        }
      }
      if (2 * cue.played === cue.clip.length)
        this.receipt(cue, cue.applied === cue.frame ? "exact" : "late");
      else if (!absolute && this.final && !this.used) this.receipt(cue, "ended");
      else this.cues[kept++] = cue;
    }
    this.cues.length = kept;
    for (let i = 0; i < left.length; ++i) {
      left[i] = Math.max(-1, Math.min(1, left[i]));
      right[i] = Math.max(-1, Math.min(1, right[i]));
    }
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
    if (first >= left.length) {
      if (this.cues.length) this.mixCues(left, right, 0, 0);
      return true;
    }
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
    if (this.cues.length) this.mixCues(left, right, first, count);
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
