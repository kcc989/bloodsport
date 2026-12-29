# Bloodsport audio regions

Start with [one voice and two blocks](../../examples/audio/README.md)
using `examples/audio/run.sh --first`. For the full demo after
`scripts/bootstrap.sh`, run `examples/audio/run.sh` with Python 3,
shasum and Clang. Set BLOOD to an absolute compiler path to override
the bootstrap. The default uses the vendored audio core. Set BLOOD_SOURCE
to a Blood checkout to verify an external copy. The runner verifies the
three required Blood 0.0.25 source files,
compares the extracted mixer against vendored Bloodshot, checks and tests a
temporary workspace and runs a native release app. It verifies the resulting
PCM and saves it to `target/audio.wav`.

Add the adapter and Blood's audio package as dependencies as in
`examples/audio/package.blood`. The upstream package declares Fs for WAV
I/O. Mixing itself needs no host services. The example supplies a stereo
test impulse, retains its own source and destination and writes the result.

`bloodsport.audio.mix_region` adds a half-open source range (nanoseconds)
into a caller-owned interleaved stereo float buffer at an explicit offset
relative to that buffer. The gain is dB and fades are milliseconds. Source
and destination sample rates may differ. Use positive rates up to 768 kHz
and finite samples and controls. Empty ranges do nothing. Output truncates
at the destination length. Mixing does not limit peaks. Resampling can
allocate, so prepare buffers outside real-time callbacks.

Extraction keeps
the upstream functions intact and changes the namespace. To regenerate,
run `packages/audio/extract.sh > packages/audio/region.blood` from the root
and inspect the diff after any vendor change. The MIT notice covers both
sources. See vendor/bloodshot/THIRD-PARTY-NOTICES.md for upstream notices.

## Streaming and spatial buses

Run `examples/audio-sdl/run.sh` with SDL2 development files to exercise a
stream, two listener orientations, a stereo send and captured queue output.
See examples/audio-sdl/main.blood for the full application loop.

- Create one mono `stream(rate, capacity)` per source on the application thread.
  Capacity rounds up to a power of two, with a maximum of 1048576 samples.
  Push normalized float chunks, checking available space. A rejected chunk
  leaves all pending samples intact. No background reader or automatic clock.
- Use `gain_at(listener, emitter)` to calculate equal-power left/right gains
  from the listener's nonzero right axis. Positions use the same units as
  reference_distance. Level falls off with inverse distance outside the
  reference radius. Gain accepts -120 to +24 dB. Center pan is unity per
  channel. Hard pan can exceed unity, so allow mix headroom.
- Render into a same-rate stereo audio.Buffer bus at an explicit frame offset.
  The result reports frames consumed. On underrun the remaining mix is left
  untouched. Clear bus samples yourself before reusing the buffer. Multiple
  streams can accumulate into one bus. Use send to add the complete bus to a
  same-rate master with its own offset and dB gain. There is no limiter.
- Submit the master to an output adapter. SDL requires 48 kHz and finite
  samples within [-1, 1]. The package does not own voices, devices or a world.

The ring is Blood v0.0.25 pkg/audio/core/ring.blood with a namespace change.
Verify extraction with `packages/audio/extract-ring.sh | cmp - packages/audio/ring.blood`.
The extractor checks the upstream SHA-256 before emitting source.

## Timestamped voice pool

Create a mixer with a distinct nonzero application-assigned owner ID, the
first absolute frame number, a budget from 1 to 1024 voices, and an owned
bank of stereo audio.Buffer clips at a common sample rate. Supply normalized
PCM and resample other rates before registration. Never reuse an owner ID
while older voice handles could still exist.

- play reserves a slot immediately, even for a future start. A full pool
  rejects requests and leaves existing voices playing. available includes
  only free slots. Voices expire at their natural end or exclusive stop frame.
- pitch plays a new voice at 0.25 to 4 times its rate, so one clip can give many
  notes. Call it before the first mixed frame, stop or automate. It reads
  between samples in a straight line and does not filter: at high rates a
  clip with much treble can alias.
- automate accepts linear amplitude in [0,16], an absolute start frame and
  duration in frames. Schedule up to eight non-overlapping changes per voice
  in chronological order. Step or zero duration applies at the first frame.
  Other curves reach the target at start plus duration. Each processed
  change releases its queue slot. stop can truncate a ramp.
- mix adds into a caller-owned stereo block at the exact current frame.
  It advances by the block length only on success. Clear reused buffers
  explicitly and reserve headroom for simultaneous voices. A stale voice or
  a handle from another owner cannot change a reused slot.

The native example checks every sample of two overlapping voices and times
32 simultaneous gain ramps. The Chromium fixture builds the same overlap
function as Blood WASM and verifies its PCM through an AudioWorklet, including
silence after stop. Run `examples/audio/run.sh` then
`python3 examples/audio/browser.py` with wasm-ld, Chromium and Playwright.
The browser test measures the whole short overlap fixture including pool
creation. Its timing is separate from the native sustained mix benchmark.

Verify the upstream automation curves with
`packages/audio/extract-curve.sh | cmp - packages/audio/curve.blood`.

### Moving voices and processing buses

Call `mixer.place(voice, .Some(emitter))` to update one source and
`mixer.listen(listener)` to update all positioned voices, including scheduled
ones. Changes apply from the next block. Use dual mono clips for point sources.
Each stereo channel gets its own gain without crossfeed, so hard panning a
stereo clip can silence one channel. Pass `.None` to remove positioning.
Gain automation multiplies these gains independently.

`mixer.route(voice, index)` selects one of up to 64 caller-owned destinations.
`mix_buses(at, mut buses)` accumulates one block into equal-size stereo buffers
at the mixer rate. Clear them before reuse if needed. A missing active route,
format mismatch or timestamp error leaves the clock and samples untouched.
Ordinary `mix` supplies bus zero only. Reused slots start unpositioned on bus zero.

Apply `saturate(mut bus, drive, wet)` before sending to a master. The fixed-cost
per-sample effect uses Blood's vendored `pkg/audio/core/fast_math.blood` tanh7
with drive 0–16. Fully wet output is bounded to ±1. Partial wet blends the
unclipped input, so check headroom after mixing. A release run of
`examples/audio/run.sh` measured 24,605 ns per 128-frame block of 32 ramping
voices (1,000 blocks, spatial balance at unity, no saturation). The separate
four-frame stereo fixture tests two emitters, listener rotation, distance
changes and saturation through both native Blood and Chromium AudioWorklet.

### Bounded streaming stress

Run `examples/audio/stress.sh` on Linux with Blood 0.0.25, Python 3 and Node
24. It checks 30 simulated minutes at 48 kHz through the native mono stream
and through the production JS producer and AudioWorklet processor. Node
provides a synchronous virtual clock and message transport. This accelerates
queue and PCM checks without simulating browser scheduling delays. Use
`examples/audio/browser.py` after the ordinary native demo for real Chromium
worklet and device-state checks.

Each run verifies 86,400,000 stereo output frames in 128-frame quanta.
One 512-frame block per four seconds is withheld. Both paths verify 230,400
silent frames, recovery, and 168,300 rejected pushes against full queues.
The JS run also checks ring identity, consumed totals, disconnection, port
cleanup, stale operations and post-GC heap growth. The Linux native runner
sets a 128 MiB address-space cap. Node uses a 64 MiB old-space limit.
One local run took 878 ms native (3,188 KiB peak including launcher) and
4,379 ms JS (41,532 KiB peak RSS, +9,456 live heap bytes, unchanged array
buffer total from warmup to close). These are virtual-sink results.

### Importing short clips

Pass a byte slice to `bloodsport.audio.import_wav(bytes, mixer_rate)` during
loading. The vendored MIT Blood 0.0.25 decoder accepts mono or stereo RIFF
WAV (PCM 8/16/24/32, float32 or supported extensible variants) and doubles
mono into both channels. Source samples must be finite within ±1. The Blood
polyphase resampler converts once and clamps overshoot. Success returns a
stereo audio.Buffer ready to move into a bank. Unsupported data, files over
8 MiB, rates outside 8–192 kHz, empty output and output over 2,880,000 frames
return None. Decoding allocates before the output-frame check, so never call
this in the audio callback.

For trusted local FLAC, Ogg Vorbis, Ogg Opus, MP3 or WAV files use
`python3 packages/audio/prepare.py input.flac output.wav`. This optional
offline tool runs an installed FFmpeg with one demuxer and pipe-only access.
It creates a new 48 kHz stereo PCM16 file (up to 32 MiB input and 40 seconds
of decoded output). FFmpeg applies channel conversion. Lossy codec delay or
padding may change length, so author loop points against the resulting WAV.
No FFmpeg binaries or codecs are distributed. Check the licenses in the
installed build with `ffmpeg -L`.

`python3 examples/audio/formats.py` requires FFmpeg with FLAC, libvorbis,
libopus and libmp3lame encoders. It generates a short pulse locally, converts
each format via the CLI, then compares each sample from native Blood with
the resulting PCM16 bytes. FFmpeg 7.1.5 on Debian yielded 12,000 frames
for FLAC, 12,992 Vorbis, 12,000 Opus and 12,719 MP3. The native FLAC-derived
WAV decode and copy took 73 µs in one run, excluding the offline conversion.

### Priority cues and delay sends

`Mixer.play` continues to reject full pools. `Mixer.play_priority(clip, gain,
priority)` requests immediate playback. A free slot always wins. Otherwise
only a strictly lower priority playing voice can be stolen. Ordinary voices
have priority zero and future reservations stay protected. Lowest priority
loses first, then greatest age (saturating at 16,777,215 frames), then lowest
slot index. A successful steal invalidates the victim immediately and resets
automation, placement and routing. This is a hard cut. Schedule your own fade
before releasing a voice if discontinuities are undesirable.

`delay(ms, feedback)` prepares Blood's 48 kHz PingPongDelay with 20–1300 ms
delay, feedback 0–0.82 and two fixed 65,536-sample lines. Call
`delay.process(mut bus, wet)` on successive blocks, including silent ones to
render the tail. Wet ranges from 0 to 1. Invalid controls or samples outside
±32 reject a block. Reset clears filter and delay state. Check headroom before
submission. The implementation reuses the pinned MIT Blood voice picker,
Cytomic filters and tape delay. Regenerate effect_core.blood with
`packages/audio/extract-effects.sh` using a full Blood checkout in BLOOD_SOURCE
or the pinned downloads.

The audio app routes a moving emitter through a delay bus, rotates the
listener and replaces a low-priority cue while another source keeps playing.
One native run rendered 4,096 frames in 543 µs including setup. The release
app produces target/spatial.wav. The Chromium fixture renders the same app
as Blood WASM through an AudioWorklet and compares every output sample
against that native float WAV. The measured maximum difference was zero.

### Streaming decoder output

`stereo16()` creates an eight-byte state for raw interleaved stereo PCM16LE.
Pass arbitrary byte chunks and a reusable interleaved float destination to
`reader.decode(bytes, mut output)`. Success consumes the entire chunk and
returns complete frames, retaining up to three bytes. None leaves state and
output untouched. An even output length of `2 * ceil(bytes.len() / 4)` is
sufficient. Require `reader.aligned()` at EOF and use a fresh state after
seeking. This is the same signed conversion as Blood 0.0.25 buffer.blood
wav_decode_pcm16. Strip any container header and supply matching rates.
The caller owns I/O, decoder tasks and backpressure.

See `examples/audio-sdl/pipe.sh` for a streaming FFmpeg producer and
`examples/audio/browser.py` for the WebAssembly reader and AudioWorklet.

### Choosing attenuation and source direction

Listener.right is the positive pan axis in world coordinates. The mixer
normalizes it. Rotate it with the listener. Vertical components contribute
to both pan and distance. Emitter.forward points out of the source and
rear_gain controls the back lobe. The default rear_gain of one is
omnidirectional. With a lower value in [0, 1], supply a nonzero forward
vector. Head-on gain is one, side gain is (1 + rear_gain)/2, and rear gain
is rear_gain. Between them gain varies linearly with the cosine of the
angle toward the listener. Coincident positions use unity directivity.

Choose Emitter.attenuation per source. For distance d and positive reference
radius r, Uniform stays at one. Inverse (default) uses r/max(r,d).
InverseSquare squares that amplitude. Linear(far) is unity through r and
falls to zero at far, which must exceed r. These amplitude policies combine
with gain_db, directional gain, stereo balance and voice automation.

### Stereo filters

`bus_filter(rate, mode, hz, q)` wraps two independent Blood Cytomic SVFs.
Choose LowPass, HighPass, BandPass or Notch. Accepted rates are 8–192 kHz,
cutoff 12 Hz through 0.42 times the rate, and Q 0.5–8. Use tune between
blocks to preserve histories. Use reset for a discontinuity. process takes
a linear wet fraction [0, 1] and updates the filter even at zero wet.
Reject input peaks over 32 before processing. Leave headroom for resonance.
A release run of examples/audio/run.sh measured 5,784 ns per 128-frame
block for clearing, retuning, filtering and stereo delay. Blood reported
zero additional heap allocations over 10,000 blocks after setup. Chromium
and native matched across all 4,096 frames of the directional playback demo.

### Optional spatial sends

Keep one `bloodsport.audio.spatial_send()` per source in your own
application data. Clear two equal-sized stereo buffers once per block,
then call the source's `mix(listener,emitter,routing,mono,mut dry,mut fx)`
for each source. Each call adds to both buses. The caller controls source
lifetimes, listener pose, PCM, rates, routing and effect processing.
Run a shared delay or filter on the effect bus after accumulating sources.
Leave headroom and limit the final sum before device output.

Routing.direct, Routing.send and Routing.occlusion each range from 0 to 1.
The dry target is gain_at multiplied by direct and by (1 − occlusion).
The effect target is gain_at multiplied by send. Supply your own occlusion
estimate and change send independently to model indirect sound. The adapter
does no ray queries. It interpolates all four channel gains from their
previous values over the current block, starting at silence on first use.
A successful call returns the unscaled spatial gain. Invalid routing, pose,
buffer shape or mono samples outside ±1 leave gains and buffers unchanged.
For silence between events either feed zeros or replace the send state
to fade in the next event. Each bus must have one stereo frame per input
sample and the same nonzero sample rate. No resampling occurs.

The Soundwalk example uses this path in both native export and live WASM.
In one Linux release run of examples/audio/run.sh, 32 source sends with
varying occlusion, a moving listener and one shared delay averaged
19,991 ns per 128-frame block over 2,000 blocks. Blood reported zero heap
allocations inside that loop. The measurement excludes device playback.

### Reusable spatial effect bus

For an optional direct low-pass and separate ping-pong echo, construct
`spatial_bus(frames,cutoff_hz,delay_ms,feedback)` once outside the render
loop. The bus owns two stereo buffers and the existing BusFilter and Delay.
It uses 48 kHz and accepts 1–16,384 frames. Its owner supplies the
listener, a separate SpatialSend per emitter and normalized mono blocks.

- Call begin once. It clears the two accumulators, preserving effect tails.
- Add each source via add, passing its mutable send, listener, emitter,
  routing and mono samples. A successful add advances that source's ramp.
- Call finish with a wet fraction in [0,1] and exactly twice the frame
  count of output floats. The return value indicates success. Output is
  interleaved stereo clamped to ±1. Empty blocks still advance effects.
- Invalid size or wet fraction leaves the block open for retry. A repeated
  begin fails until finish succeeds or reset explicitly abandons the mix.
  Keep accumulated channels within ±32 to avoid rejecting the block.
- reset clears the bus's filter and delay histories. Separately reset any
  source ramps you want to restart. Neither action drops the allocated
  buffers. Release the owning Blood value when done. Reset clears the
  full delay ring, so schedule it outside time-critical callbacks.

See [Gravel Yard](../../examples/yard/README.md) for a standalone example
with the same four source states and bus logic in native and browser builds.

### Ownership and queue boundaries

Use [the installed proximity consumer](../../examples/audio/proximity/README.md)
to build just navigation and audio on Linux and WASM. It passes positions
and mono samples into an application-owned mixer and checks the delayed
tail after sources leave range. No solver or renderer is required.

For live use, reserve output room before advancing input cursors or
mixing. Keep one SpatialSend per source and one SpatialBus per independent
effect tail. Reset the outgoing send when recycling a source slot. A bus
reset affects every source sharing its history. At 48 kHz choose a delay
from 20 to 1,300 ms, feedback from 0 through 0.82, and wet blend from 0
through 1. A zero wet blend still advances the delay. Feed empty mixes
through finish to render tails. After a failed submission retain the
rendered block for retry so effects and playback cursors advance once.

The [Web Audio adapter](../../backends/audio-web/README.md) tracks queue
depth and contiguous gaps. A successful play or resume only confirms
queue activity. Use gap counters alongside the chosen block size and
queue target. Device and acoustic latency require separate measurements.

### Optional queue feedback

`QueuePolicy.observe` is a pure calculation. Use it with a single
producer, a device queue or an offline simulation. Choose the target
range, low-water reserve, growth increment and recovery period in
sample frames. This example starts at 40 ms on a 48 kHz stream.

```blood
let policy=bloodsport.audio.QueuePolicy {
    block:480,minimum:1920,maximum:5760,
    reserve:720,boost:960,stable_frames:48000
}
let budget=bloodsport.audio.QueueBudget {target:1920}
// The device consumed 1,440 frames and has 480 left.
let .Some(h)=policy.observe(budget,480,1440,0) else {return false}
assert h.pressure is .Low && h.refill_blocks==5
budget=h.budget
```

Pass current pending frames, **new** consumed frames and **new** missed
frames. Subtract successive snapshots of cumulative counters. On a new
device or counter reset, establish a fresh baseline and budget. Include
unacknowledged submissions in pending. If the device cannot distinguish
an exact drain from a gap, pass zero missed and rely on the reserve.
Pressure describes the reported interval only.

- Missed or Low increases the target by one boost, up to maximum.
  Missed takes precedence. Low needs consumption and pending below reserve.
- Healthy advances the stable counter by consumed frames. After a complete
  interval the target drops by one block and stability restarts at zero.
  Idle polls leave both values unchanged.
- Submit up to refill_blocks. When zero, wait for at least wait_frames
  to drain before another block fits. A decrease never discards PCM.
  Check actual submission success separately.

Use nonzero block and stable_frames, a minimum of at least one block,
and a maximum within your device capacity. Minimum, maximum, target and
boost must be whole blocks. Reserve cannot exceed minimum minus one
block. The function rejects inconsistent settings or state with None.
Equal bounds hold a fixed target while preserving pressure reports.
The helper allocates no buffers and owns no clock, world or device.

### Preparing for a known scheduling gap

Call `policy.cover(pending,horizon)` just before starting work that will
prevent a refill. Supply a horizon in frames that includes your expected
job duration, callback jitter and the next refill cost. For example, a
95 ms job plus 45 ms of margin at 48 kHz needs 6,720 frames.

```blood
let p=bloodsport.audio.QueuePolicy {
    block:960,minimum:3840,maximum:7680,
    reserve:1440,boost:1920,stable_frames:96000
}
let .Some(plan)=p.cover(3712,6720) else {return false}
assert plan.blocks==4 && plan.projected==7552 && plan.shortfall==0
```

Submit up to `blocks` complete blocks if the source and sink allow. The
plan rounds up to cover the job, then caps by whole blocks that fit under
maximum. It returns None for a malformed policy or pending above maximum.
`projected` assumes no consumption during submission. `shortfall` is the
remaining uncovered frame count even after a successful refill. Split or
defer the job if needed. Check each actual submission and account for
frames consumed while filling. An acknowledged queue depth can lag behind
the sink.

This calculation leaves the adaptive budget unchanged. After the job use
`observe` as usual, allowing any extra queued PCM to drain. Advance filling
requires known source data. It increases the delay before later controls
can affect playback. Do not advance a simulation or its input clock just
to meet an audio target. See [Lockgate](../../examples/lockgate/README.md)
for a comparison with a reactive producer.

### Measuring when to yield

Use `CheckpointPolicy.advise` in a producer that can yield between complete
units of work. Inputs are completed steps, elapsed microseconds in the
current batch, and the acknowledged queue depth **at batch start**.
Passing the current depth instead would charge playback twice. Read the
clock and queue in the application. No threads, timing calls or submission
occur inside the helper.

```blood
let p=bloodsport.audio.CheckpointPolicy {
    minimum_steps:2,maximum_steps:16,budget_us:22000,
    rate:48000,capacity:7680,reserve:1920
}
let .Some(a)=p.advise(4,8000,2400) else {return false}
assert a.window_us==10000 && a.reserve_limited && a.due
```

Above the 1,920-frame reserve the producer has 480 frames, or 10 ms.
After four steps averaging 2 ms each, a fifth is predicted to reach that
limit. Yield and refill, then reset the step count and elapsed clock and
sample the new depth. The usable time is the smaller of the explicit
budget and the duration of queued frames above reserve, rounded down
to whole microseconds. The minimum step count takes precedence even at
zero headroom. The maximum forces a checkpoint even if the clock has
not advanced. Set both counts equal for fixed batches.

Use positive ordered step limits, a positive budget and sample rate,
and a reserve below capacity. Invalid parameters or depth above capacity
return None. The helper cannot preempt a slow step, detect stale queue
reports or anticipate a sudden cost increase. Check the actual sink and
record the chosen ticks separately if the application requires replay.
