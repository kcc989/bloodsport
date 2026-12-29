# Scheduled Web Audio output

Import `play` and `capabilities` from `output.mjs`. Supply an existing
AudioContext or OfflineAudioContext and decoded AudioBuffer. The application
owns permission, resume, destination routing and context shutdown. A live
browser may require a user gesture before resume. The adapter never resumes
a suspended context.

```js
const buffer = await context.decodeAudioData(wavBytes);
const t = context.currentTime + 0.05;
const voice = play(context, buffer, t, 0.5);
voice.setGain(0.25, t + 0.1);
voice.stop(t + 0.15);
```

Use absolute context seconds and nonnegative linear gain. The optional fifth
argument routes to an application bus. The sixth is the pitch, from 0.25 to 4:
2 plays the clip twice as fast and one octave up. Stop follows AudioBufferSourceNode
semantics, so a later call replaces a pending stop. On the ended event the
adapter disconnects both nodes and future updates return false. Release voice
references after use. Discard all outstanding voices on context shutdown.

Run `examples/audio/run.sh` then `python3 examples/audio/browser.py` from
the root with Playwright for Python and Chromium. This verifies the native
Blood WAV in a real browser's offline renderer, including channel values,
start, gain change, early stop and stale voice behavior. No WASM module or
physical output device is involved. Tested with Playwright 1.62.0 and
Chromium 156.0.8078.79 on Linux.

## Bounded stream

Serve output.mjs and queue-processor.mjs together over HTTPS or localhost.
Check capabilities(context).streaming and handle rejection from openStream
if module loading or processor creation fails.

```js
const stream = await openStream(context, 4096, destination);
if (!stream.push(stereoBlock)) throw Error("Invalid or oversized first block");
await stream.sync();
stream.start(context.currentTime + 0.05);
// Push more blocks from the application loop while stats().available permits.
// Call stream.close() during teardown.
```

Supply normalized interleaved stereo Float32Array data at the context rate,
up to the chosen capacity of 1–1048576 frames. Push copies the block and
returns false on invalid data, backpressure or a closed stream. The host
counts in-flight blocks toward capacity. Only one start is accepted. Missing
frames render silence. Refill resumes on the next available render quantum.
Stats show acknowledged frames. Await sync() to flush pending counters
including underruns during silence. It confirms delivery to the processor,
not audible playback. Close discards queued data, resolves pending syncs
with false and disconnects the node. Processor errors set state to failed.

## Output changes

Use observeDevice(context, listener) to receive state, sink and device-list
changes where available. Call the returned unsubscribe function during
teardown. Capability values are snapshots. Selection support means the
context exposes setSinkId, without implying permission. Await
selectDevice(context, sink) for selected, unsupported or closed. The browser's
original DOMException is forwarded on failure. The application supplies the
sink and owns user consent.

The browser fixture checks a 4096-frame offline render with start at frame
33, an underrun of 991 frames and refill at frame 2048. Three runs took
2.0–2.6 ms including suspend, synchronization and resume on Chromium
156.0.8078.79, Xeon Platinum 8573C. It exercises a live silent sink and
state events. Selection failure uses an injected NotFoundError. Physical
hotplug, speaker latency and real permission prompts remain unverified.

`output.d.mts` describes device notifications, asynchronous output selection,
voices and stream states for TypeScript consumers. The queue's
`refill(target, block)` returns the whole blocks needed up to a target queue
depth or "invalid", "closed" or "failed". Units are stereo frames. Pending
includes in-flight messages until consumption is acknowledged, so the count
is conservative. A suspended context can still be primed. The caller chooses
when to retry, resume or stop. No timer is created by the adapter.

The live Chromium 156 silent-sink proof acknowledged 16,384 frames at 48 kHz
in 340.7 ms with no missed frames reported through the last consumption
message. This measures queue drain. The separate offline proof checks exact
PCM, deliberate starvation and recovery. Neither test measures speakers.

`decodeStereo16(api, chunks)` in pcm16.mjs is a pull-based async generator
for raw stereo PCM16LE bytes, e.g. from a ReadableStream. Use the Blood
exports in examples/audio/import.blood plus the WASM allocator. Supply
ordinary JS byte arrays outside WASM memory. Each yielded Float32Array owns
up to 512 frames. Queue at the source rate and retry the same block when
space becomes available before requesting another. Stop iteration on output
failure. The generator releases scratch storage on completion, exception and
consumer break. An incomplete final frame raises RangeError.

The browser proof feeds 3,071-byte chunks through Blood and compares all
9,600 frames rendered by an OfflineAudioContext against the original bytes.
It checks cleanup on all three exit paths. This adapter handles fragmented
PCM, while compressed sources need an upstream decoder.

### Reset during a seek or source change

Call `await queue.reset()` before submitting the replacement PCM. It
disarms the start time and discards unread frames in the same processor.
During the round trip the state is resetting. Push, sync, start and a
second reset return false (asynchronously for sync and reset). Refill
reports resetting. A successful reset returns true and leaves an empty
ready stream. Prime and start it explicitly. If close or processor failure
wins the race, reset resolves false. The caller still owns the context.

Stats.discarded counts frames explicitly removed by acknowledged resets.
Consumption and underrun totals are cumulative. Frames rendered before
the reset reached the worklet cannot be recalled from the device. For a
deterministic timeline suspend first. The Chromium offline test resets
with 1,024 pending frames and verifies both channels after restarting at
frame 2,048. It also closes a live silent stream during a pending reset.

### Event-driven refill and finite playback

A single producer can await `queue.waitForRoom(target, block, timeoutMs)`
before generating a block. The next consumption report that leaves
at least one block under the target resolves true. This is a snapshot,
so check push's result too. A concurrent wait, invalid bounds, timeout,
reset, close or processor failure resolves false. Timeouts are positive
integer milliseconds up to 2147483647. Prime before waiting if paused.

Use `queue.push(samples, true)` for the final nonempty stereo chunk.
The final marker travels with the samples. An unfilled tail in the
last render quantum and later silence are excluded from underruns.
Earlier gaps still count. The stream rejects further pushes and waits
until reset. Stats pending and refill describe physical queue space.
Sync before reading counters on a stalled open-ended stream. The Node
stress test checks an exact 128-frame gap before a 17-frame final chunk,
timeout, cancellation, reset and reuse. See examples/lockgate/live.mjs
for one application-specific buffering policy.

### Queue health

`stream.health()` reports the latest acknowledged dropout counters plus
the current producer-side queue estimate. Use `await stream.sync()` before
reading an idle or starved worklet. An empty processor intentionally
does not post on every quantum. A sync never breaks one continuous gap
into several events.

- `gaps` counts intervals of missing frames after scheduled start. The
  intentional silence after a terminal chunk is excluded.
- `resumed` counts gaps followed by actual queued frames, even when those
  samples have zero amplitude. `cancelled` counts open gaps interrupted
  by an acknowledged reset. Close terminates messaging and preserves the
  last received snapshot without inferring recovery.
- `openGapFrames` is zero between gaps. `longestGapFrames` includes the
  current gap. `longestGapMs` converts by the context sample rate. The
  running totals and maximum persist across resets.
- `queuedMs` and `peakQueuedMs` reflect submitted frames awaiting
  acknowledgement, including messages still in transit. These exclude
  device latency. `stream.stats().underruns` still counts missing frames.

Run `node --expose-gc examples/audio/stress.mjs` for the accelerated
30-minute queue test. It checks 450 recovered 512-frame gaps, a 128-frame
gap before a short terminal chunk and a 751-frame gap observed across six
syncs before reset. The browser test in examples/audio/browser.py checks
a 991-frame interrupted gap. Lockgate displays recoveries and the longest
observed gap after a live crossing.

#### Locating missing audio

The following `health()` counters persist across acknowledged resets.

* `emptyQuanta` counts full render quanta lost to starvation.
  `partialQuanta` counts underfilled quanta, including a gap beginning
  partway through a scheduled start quantum. Use `stats().underruns`
  for the exact frame count. A gap adds silence and delays playback.
  The queue never skips a source block to catch up.
* `firstGapAt` and `lastGapAt` give the number of PCM frames delivered
  when the first and most recent gaps began. Both start at null. For
  960-frame chunks, 16,320 means the gap began just before chunk 17
  (zero based). Discarded frames do not advance this playback cursor.
* `lastDiscardAt` and `lastDiscardFrames` give the start and length of
  the most recent nonempty interval discarded by reset. This offset is
  in accepted input frames, including prior discards. A rejected push
  never advances it. Values start at null and zero. Await `reset()` before
  using these values. Closing without reset cannot recover unacknowledged
  consumption.

The accelerated queue test exercises a 384-frame discard after consuming
128 frames of a 512-frame chunk. The Chromium offline test distinguishes a
95-frame gap tail and seven empty 128-frame quanta before cancellation.

## Optional block timing and late acknowledgments

```js
const stream = await openStream(context, 7680, destination, 150);
// Push the application's audio and start the stream as usual.
const snapshot = await stream.timeline();
if (snapshot) console.table(snapshot.blocks);
```

The fourth argument records the first 0–4096 accepted blocks of each
reset epoch. Zero disables tracing by default. The page and worklet
reserve ten Float64 values per recorded block combined (320 KiB at the
maximum), independent of PCM capacity. A snapshot copies the recorded
metadata on request. No per-block telemetry messages or audio copies
are added. Call between tests or after playback to avoid disturbing
timing. Only one read can be outstanding. A disabled, resetting, failed,
closed or already-reading stream returns null. A reset clears the
recorded prefix and overflow count on acknowledgment. A read ordered
before reset still returns the earlier epoch.

Each row describes one accepted push. `sourceFrame` is the initial
zero-based frame in that epoch and `frames` is its length. All other
frame positions use the context's sample rate and absolute time.

- `wallMs` is page performance.now() at enqueue. `enqueueFrame` and
  `postedFrame` bracket postMessage on the page context clock.
- `pendingBefore` includes in-flight blocks. `ackEnd` is the exclusive
  end of the latest acknowledged nonempty render span. `ackReceived`
  is the page context frame when its report arrived. Both use -1 before
  any consumption report.
- `arrivalFrame` samples the worklet clock in its message handler.
  `firstFrame` records the first rendered sample with its within-quantum
  offset, or -1 while unplayed. `snapshot.omitted` counts accepted blocks
  after the prefix. Invalid and refused pushes never take a slot.

Compare successive first frames against the previous block length to
measure gaps. Compare wall intervals separately. Context time advances
in quanta and may stop while the wall clock advances. These counters
cannot measure speaker latency or isolate browser IPC cost.

A delayed consumption report can make the producer overestimate queued
audio. `stream.refill(target, block, maxExtraFrames)` optionally raises
the target by at most the third argument, in frames. The increase also
cannot exceed elapsed audio frames since the last acknowledged span,
reservations remaining at that acknowledgment, or unused capacity above
the target. The return value is still whole blocks. This hint never
releases reservations. Waiting for room, normal backpressure and the
default two-argument behavior stay unchanged. Clock age can include
silence and in-flight work. Choose a nonzero allowance only if additional
queue delay is acceptable.

`examples/audio/stress.sh` holds consumption reports after 512 frames of
a 2,048-frame fill. At frame 2,048 the producer can submit once before
another 1,024 frames render. The default refill submits 512 frames and
misses 512. A 1,024-frame allowance submits 1,536 and misses zero within
the 3,072-frame capacity. The test uses simulated ports and a virtual
clock. See the [Lockgate measurements](../../examples/lockgate/README.md#block-timing)
for real Chromium scheduling under a silent sink.

### Producing PCM in a dedicated worker

If page work routinely runs longer than your target queue, move the
producer into an application-owned module worker. The queue still copies
and validates each interleaved stereo Float32 block. One transferred
MessagePort carries PCM and acknowledgements directly between the worker
and the worklet. A second carries termination from the page even if the
audio context stops processing. This requires AudioWorklet and transferable
MessagePorts. No shared memory or cross-origin isolation is needed.

```js
// Page, after resuming the application-owned 48 kHz context.
import {openWorkerStream} from "./output.mjs";
const owner = await openWorkerStream(context, 3840);
const worker = new Worker("./producer.mjs", {type: "module"});
function stop() {
  owner.close();
  worker.terminate();
}
worker.onerror = stop;
const {endpoint} = owner;
worker.postMessage(endpoint, [endpoint.port, endpoint.control]);
// Call stop() on teardown. Create a new owner for a replacement worker.
```

```js
// producer.mjs, with an application-supplied incremental decoder.
import {bindProducer} from "./output.mjs";
import {decode960} from "./decoder.mjs";
self.onmessage = async ({data}) => {
  const queue = bindProducer(data);
  let primed = 0;
  try {
    while (await queue.waitForRoom(3840, 960, 3000)) {
      if (!queue.push(decode960())) break;
      if (++primed === 4 && !queue.start()) break;
    }
  } finally {
    queue.close();
  }
};
```

Transfer the endpoint once, unmodified. The worker owns the source
position and the only producer. Count all in-flight PCM against capacity.
Only one room wait and one sync may be outstanding. Start defaults to the
next available render span. A supplied start time uses absolute context
seconds. Workers lack a live context clock, so use the two-argument
`refill` and queue health counters here. Page-only timing snapshots and
clock-based catch-up are unavailable. Await `reset()` to discard pending
audio before priming and starting a replacement on the same worker.
For finite sources mark the final push and allow pending frames to
drain before close. Close cancels playback and releases the graph.
Do not rely on in-flight controls taking effect synchronously across
threads. The application must also cancel outstanding decoder work.

See [Lockgate's producer comparison](../../examples/lockgate/README.md#isolating-the-pcm-producer)
for a finite example. Workers can still miss deadlines under contention.
Control changes sent from a blocked page also arrive late.

### Optional transient lane

For short stereo cues, reserve 1–16 slots with the fourth argument to
`openWorkerStream`. Zero disables the lane and preserves the existing
worker path. The caller chooses the destination bus, stereo gains, clip
data, clock, frame target and late policy. This page-side method adds
PCM in the worklet after the buffered worker mix and before the selected
destination. It does not revise the worker's spatial sends or effects.

```js
const owner = await openWorkerStream(context, 3840, effectsBus, 4);
// Transfer owner.endpoint to the PCM worker as above. After priming:
const receipt = owner.transient({
  id: 41, generation: 1, frame: 16037, late: "drop", samples: stereoClip
});
if (receipt === "disabled" || receipt === "full") {
  // Optionally route this command through the buffered producer instead.
} else if (typeof receipt === "string") {
  console.warn(receipt);
} else {
  console.log(await receipt);
}
```

- Supply 1–4,096 interleaved stereo frames at the context sample rate
  as a Float32Array in [-1,1]. The method copies accepted samples.
  Pending transfers, scheduled clips, playing clips and undelivered
  receipts all reserve slots. At most 512 KiB of accepted PCM payload
  can be outstanding at once. Browser message overhead is additional.
- Use a fresh, strictly increasing nonnegative safe integer ID for every
  attempt, including across resets. Old IDs return `duplicate`. Even
  `full` and `disabled` consume the ID so a cue diverted to a fallback
  cannot be posted again. Other synchronous refusals are `invalid` and
  `closed`. Once a promise is returned, do not send a second copy.
- Generation starts at 1. After a successful producer reset use the next
  generation and restart the source frame count at zero. Have the worker
  tell the page when the reset is acknowledged. Messages on the cue and
  producer ports can arrive in either order. Wrong generations resolve
  as `stale`. Reset terminates queued and active cues as `cancelled`.
- `clock: "source"` is the default. Frame numbers start at zero for
  each generation and advance only with consumed PCM. A gap pauses
  these cues, including clips that were already playing.
- `clock: "context"` uses absolute Web Audio sample frames. It works
  before the source starts, during underruns and after final drain as
  long as the graph is rendering. Suspending the context stops this
  clock. Reset cancels both kinds of cue without rewinding context time.
- Both clocks share slots and IDs. `late: "next"` starts an overdue cue
  at the next writable frame on its clock. `"drop"` skips it. The worklet
  adds overlapping cues in submission order using Float32 accumulation,
  then clamps each mixed channel to [-1,1] once. Reserve headroom to
  avoid hard clipping. Downstream gain or mixing can still exceed unity.
- A receipt reports `clock`, `received` (cursor on arrival) and `applied`
  (first mixed frame or null) in the chosen timeline. `renderFrame`
  always gives the absolute context frame of the first mixed sample,
  or null if none. `played` counts frames mixed.
  Completed cues report `exact` or `late`. Other outcomes include
  `dropped`, `ended` for a truncated or unreachable source cue at final
  drain, and `unconfirmed` with null counters if teardown wins. Keep the
  producer open until all desired context cues finish. Unfinished source
  cues can wait indefinitely during starvation. Reset or close explicitly.

For example, schedule a separate notification 50 ms ahead even if
streaming PCM runs out. The caller chooses the lead time and policy.

```js
const ticket = owner.transient({
  id: 42, generation: 1, clock: "context", late: "next",
  frame: Math.ceil((context.currentTime + 0.05) * context.sampleRate),
  samples: notification
});
```

A context cue can fill an otherwise silent output interval. The queue
still reports the missing source frames as underruns. A context target
must reach the worklet before its deadline. Observe `renderFrame` for
software timing. No output device delay is included.

For measured behavior and the native comparison, see
[Lockgate's routing](../../examples/lockgate/README.md#comparing-transient-routes)
and [clock tests](../../examples/lockgate/README.md#cue-clocks-during-source-starvation).
