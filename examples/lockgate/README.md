# Lockgate

Run four dynamic balls through a lock gate and over a narrow bridge.
The same Blood application drives Rapier, retained Detour corridors,
avoidance and stereo effects in a Linux shared library and in the browser.
The packages share no mandatory world or scheduler.

## Run

Use Linux x86-64, Blood 0.0.25 (set BLOOD to the compiler path), Clang
and LLD 19, SDL2 development headers and libraries, a C++17 compiler, ar, Git, Rust 1.90.0 with the
wasm32-unknown-unknown target, WASI SDK 25 (set WASI_SDK_PATH), npm and
Python 3. Cargo and npm use the repository lockfiles. Recast is fetched
and checked by packages/nav/build.sh unless RECAST_SOURCE points to the
pinned checkout. Build from the repository root.

```sh
examples/lockgate/build.sh
python3 examples/lockgate/check.py
python3 -m http.server 8100 --bind 127.0.0.1 --directory target/lockgate
```

The build runs the native application and writes its reference data under
target/lockgate. Rerun that phase alone with `python3 examples/lockgate/native.py`.
The optional check requires Playwright and Chromium on PATH. Open
http://127.0.0.1:8100/ and press play. Seek to five seconds for a gate
contact, then to eight seconds for the first crossing. Change listener X
or Face south and press Remix. The audio clock drives a replay of the
browser's own simulation. Remix renders the whole clip and may interrupt
playback. The native reference files are used only by the comparison test.

## Live simulation and playback

From the same build, select **Run live simulation** or open
http://127.0.0.1:8100/live.html with WebAssembly JSPI and AudioWorklet
support (tested on Chromium 156). Press Start. Move the listener, toggle
Face south, change occlusion or open the gate before the scheduled time.
Select Scripted listener to return to the moving reference. Stop discards
pending audio. A new Start creates a fresh world, mesh, mixer and stream.
Browsers without JSPI can still play the replay page.

Run the same scripted crossing on the default SDL output with
`python3 examples/lockgate/live.py`. For repeatable validation without
physical speakers, use these commands from the repository root.

```sh
SDL_AUDIODRIVER=disk SDL_DISKAUDIOFILE="$PWD/target/lockgate/live.raw" python3 examples/lockgate/live.py
python3 examples/lockgate/check-disk.py
python3 examples/lockgate/check-live.py
```

Both hosts wait for queue space before the next physics step. Each step
produces exactly 960 stereo frames from the latest poses and contact
onsets. The listener moves from X 2 toward X 22, turns at tick 600 and
has 85% direct occlusion on ticks 150 through 284. Occlusion is supplied
by the application and leaves the echo send intact. Opening the physical
gate early changes the contacts and trajectories. These choices live in
the example, outside the navigation, audio and physics packages.

The native host defaults to three 20 ms blocks. Use `live.py --blocks 8`
for more protection against stalls, or select any integer from 2 to 8.
It primes while paused and waits in 2 ms increments with a timeout. SDL
queue sizes alone cannot distinguish an underrun from an exact drain.
The disk check rejects any internal gap.

In the browser choose an initial target of 40, 60, 80 or 160 ms. Disable
adaptation for a fixed target. Start is scheduled four 128-frame quanta
ahead after priming. While Blood is suspended via JSPI, consumption
messages wake the producer as soon as a full block fits. The default
80 ms policy uses the SDK's QueuePolicy through Blood WASM. A gap or
consumption leaving less than 30 ms queued adds two blocks up to 160 ms.
With an initial 40 ms target the reserve is 10 ms. After 96,000 healthy
consumed frames it drops one block down to the initial target. Catch-up
submissions alone cannot advance recovery. A smaller target can require
waiting again before advancing simulation. No PCM is dropped.
The final chunk ends underrun counting. Mean queued time samples the
producer's frame counter immediately after each submission. It includes
unacknowledged messages. The canvas shows the latest generated
pose, so sound can trail the display by queued audio plus device latency.
A long main-thread stall can produce silence. The page reports frames
consumed and missed. Neither queue provides a hardware latency guarantee.

Live playback reuses a mono scratch block, one stereo output block, four
send states and a spatial bus. The fixed 80,000-byte pose trace supports
drawing trails and validation. No full clip is allocated by the live player.
Web Audio copies each submitted block. The test alone fetches native trace
and PCM references. It compares the samples submitted to the worklet
and checks its consumption counters. Only SDL's disk test examines actual
device output bytes. No physical speakers were tested.

### Choosing a queue profile

The live page and `live.py --profile low|balanced|reliable` offer three
starting points. Low latency and Reliability use fixed 40 and 160 ms
targets respectively. Balanced keeps the defaults described above.
Editing depth or adaptation switches the browser to Custom. For native
custom depths pass `--blocks` instead of a profile.

Run `python3 examples/lockgate/profiles.py browser` or
`python3 examples/lockgate/profiles.py sdl` after building. Each alternates
the fixed profiles three times (six 20-second plays). Use `--repeat N` to
adjust the count. Browser runs select the actual profile control and check
all arrivals and consumption. SDL uses temporary disk captures, comparing
every sample with the reference while allowing silent boundary quanta.
These are stress measurements. A nonexact capture is reported in the
output so later trials still run. Use check-disk.py for a strict check.

On one shared Linux host both commands ran concurrently. Each Chromium
156 trial consumed 960,000 stereo frames. Underruns measure additional
silence while waiting for data. SDL disk matches count entire gap-free
reference sequences. They do not imply audible playback.

| Queue | Mean queued after submit by trial (ms) | Chromium missed frames by trial | SDL disk exact by trial |
| --- | --- | --- | --- |
| Low latency | 39.32, 39.32, 39.32 | 2,304, 11,200, 19,200 | yes, no, no |
| Reliability | 158.78, 158.78, 158.78 | 30,720, 0, 0 | yes, yes, yes |

The deeper queue had fewer affected trials but the largest single gap.
These profiles control buffering and cannot guarantee uninterrupted
playback under scheduler contention. Use measured misses on the target
system when tuning responsiveness.

### Recurring producer stalls

Run `python3 examples/lockgate/profiles.py browser --pressure --repeat 2`
to alternate fixed and adaptive 80 ms starts. Sixteen times per run
the test deliberately holds the main thread for at least 95 ms after
submitting a block. The worklet continues on its own thread. This is a
stress test. The holds are absent in normal playback.

| Policy | Mean queued ms | Gaps recovered | Missed frames | Longest gap ms |
| --- | ---: | ---: | ---: | ---: |
| Fixed | 79.2 | 18 | 20,800 | 42.7 |
| Adaptive | 139.2 | 6 | 13,696 | 86.7 |
| Fixed | 79.2 | 32 | 56,000 | 170.7 |
| Adaptive | 131.3 | 3 | 1,984 | 18.7 |

Chromium 156 consumed all 960,000 PCM frames per run, with idle output
during gaps. The four trials shared a machine with varying compilation
and test load. The adaptive trials had fewer missed frames and greater
mean queue depth. The longest gap increased in the first pair. The test
checks frame accounting, bounded queue depth and recovery, without
assuming any timing improvement or measuring speaker latency.

### Advance buffering for scheduled work

After `examples/lockgate/build.sh`, run
`python3 examples/lockgate/load.py --repeat 3`. This separate workload
uses three seconds of known spatial gravel PCM from the Blood demo.
It inserts 15 single-frame transients around the work boundaries. A
nonzero right-channel frame ID lets the harness distinguish missed
frames from quiet source samples. Every trial resets a primed 960-frame
block, then starts a new sequence and verifies all 144,000 stereo frames
in order. The diagnostic signal goes to the SDL disk driver and a
Chromium silent sink with a downstream verification worklet.

After submitting blocks 16, 46, 76, 106 and 136, the producer runs
complete eight-body Rapier junction simulations with Detour routing
and avoidance until at least 95 ms have elapsed. Chromium also paints
a canvas from the recorded trace after each simulation. Output continues
on a separate thread. Actual job counts and durations vary. The harness
never uses busy waits to simulate this work.

Both producers use an 80–160 ms adaptive target. For the second trial
of each pair, the caller additionally asks QueuePolicy.cover for enough
whole blocks to reach 140 ms immediately before each job. Normal refill
resumes afterward. Outside the load sample, the interactive player
continues to generate audio one tick at a time because it needs current
controls. Stop now waits for a reset acknowledgement and reports the
exact discarded tail before releasing the stream. The live check stops
and restarts playback and reconciles consumed plus discarded frames
against all submissions.

Three alternating pairs on Linux x86-64 and Chromium 156 gave these
results. Queue times are mean producer estimates immediately after
submission. The missed-frame counts measure internal silence between
source frames, excluding device startup and final padding.

| Sink | Policy | Mean queued ms by run | Missed frames by run |
| --- | --- | --- | --- |
| SDL disk | Reactive | 128.8, 129.1, 128.4 | 1,600, 1,600, 2,112 |
| SDL disk | With cover | 81.6, 81.2, 81.2 | 2,368, 0, 0 |
| Chromium | Reactive | 110.7, 130.0, 109.0 | 3,840, 1,408, 1,408 |
| Chromium | With cover | 82.6, 82.6, 82.6 | 0, 0, 0 |

All reactive SDL runs first starved after frame count 16,320. The first
covered SDL trial still ran out after 135,360 frames during a job that
lasted 231 ms. The producer cannot guarantee uninterrupted playback when
the job outlasts its reserve. Advance buffering raises latency around a
known job but can avoid a prolonged adaptive increase after a miss.
SDL queue depth alone cannot measure silence. The harness inspects the
disk bytes. Chromium checks reported gap offsets and counts against the
downstream PCM. Neither test measures physical device output or latency.

### Letting a long simulation yield to playback

Use a fixed job size when comparing queue policies. The original load test
executes a variable number of simulations to reach its time threshold.
These two commands each use one four-way junction simulation per trial.

```sh
python3 examples/lockgate/load.py --slices 8 --repeat 3
python3 examples/lockgate/load.py --slices 8 --bodies 200 --repeat 2
```

Choose 50–200 bodies (default 100) and a checkpoint every 1–32 simulation
ticks. Both runs use exactly the same 144,000-frame PCM trace and clicks
described above. The baseline requests 140 ms of cover and runs to
completion. The second mode checks the 80–160 ms adaptive queue between
batches. The order alternates across repetitions. The harness checks all
18 simulation outputs against the first baseline on each host, including
completion tick, route queries, contact counts and minimum separation.
Different hosts can produce different physics traces.

Each checkpoint occurs between complete 40 ms physics steps. The stride
limits simulated steps per batch. It cannot bound wall time during an
expensive step or a scheduling stall. This benchmark advances the simulation
as fast as possible, independently of the audio clock. Smaller strides
increase opportunities to cancel and refill, at the cost of more checks.
Use the reported longest batch to size a starting reserve on your target.

* On Linux, `lockgate_batch(count,stride,cancel,pcm,stats)` uses the SDL
  disk driver in the harness. Supply a nonzero cancellation tick to stop
  at the first checkpoint at or after that tick. Zero lets the job finish.
  The caller selects the cancellation tick before the synchronous call.
  The five metrics after the 18 simulation fields are mean queued ms,
  peak queued frames, job ms, longest batch ms and checkpoint count.
* Chromium uses WebAssembly JSPI to suspend the running Blood call while
  servicing the audio port. Use `trial(false,{count:100,stride:8,signal})`
  from load.mjs with an AbortSignal after staging the test PCM. The
  host yields, checks cancellation, synchronizes consumption counters
  and lets Blood choose a refill. No second job runs on the suspended
  instance. A new WASM view is acquired after each asynchronous boundary.
  Each trial owns its context, monitor, stream and simulation instance.

A cancellation unwinds the solver and corridor owners. Results stay in a
private array until all bodies arrive. Callers read the output only on
success. The tests cancel after two checkpoints, inspect untouched
sentinels, then run again. A second Chromium test aborts during active
streaming and reconciles the consumed and discarded PCM before close.
Audio already rendered cannot be recalled. No partial navigation result
or modified source clip is published.

Linux x86-64 and Chromium 156 results follow. Each row reports medians
except the worst uninterrupted batch and the per-run missed-frame counts.
Job time includes checkpoint overhead. The longest batch excludes time
spent servicing a checkpoint. Queries/s divides navigation updates by the
entire job duration, including simulation, contacts and refill work.
Queued ms is the producer's estimate after submission. Total ms spans
playback and the job, including SDL open/close on native. Browser timing
starts after module loading, stream setup and the cancellation probe.

| Bodies | Host | Ticks/batch | Job ms | Worst batch ms | Queries/s | Queued ms | Total ms | Missing frames |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| 100 | SDL disk | Full | 327 | 454 | 45,109 | 105 | 3,184 | 13,632 / 7,488 / 9,024 |
| 100 | SDL disk | 8 | 330 | 64 | 44,764 | 104 | 2,953 | 0 / 0 / 0 |
| 100 | Chromium | Full | 606 | 714 | 24,693 | 143 | 3,483 | 27,840 / 17,856 / 22,592 |
| 100 | Chromium | 8 | 567 | 37 | 26,374 | 77 | 3,060 | 0 / 0 / 0 |
| 200 | SDL disk | Full | 980 | 1,034 | 38,677 | 105 | 3,754 | 37,184 / 44,352 |
| 200 | SDL disk | 8 | 1,032 | 135 | 37,471 | 114 | 2,988 | 256 / 0 |
| 200 | Chromium | Full | 1,903 | 2,181 | 22,764 | 143 | 4,804 | 97,984 / 70,848 |
| 200 | Chromium | 8 | 1,989 | 105 | 21,325 | 106 | 3,029 | 0 / 0 |

The 200-body runs executed 37,774 / 42,408 navigation updates on
Linux / Chromium. Splitting the job reduced starvation even though job
throughput fell on both hosts at that size. One sliced SDL trial still
had a 256-frame gap. Whole-step checkpoints cannot prevent every stall.
The measurements concern queue delivery and virtual sinks only.

### Time budget and schedule replay

Run these from the repository root after building. The first command
compares fixed, measured and replayed checkpoints on both hosts. The
second reads the last successful pair of recorded schedules from disk.

```sh
python3 examples/lockgate/load.py --slices 16 --budget-us 22000 --bodies 200 --repeat 3
python3 examples/lockgate/load.py --replay target/lockgate/checkpoints.json
```

The fixed case services audio every 16 simulation ticks. The guided
case uses [CheckpointPolicy](../../packages/audio/README.md#measuring-when-to-yield)
after each complete step from the minimum onward. It estimates the next
step from the current batch average. Refill when another step would reach
the smaller of the time budget and the usable queued audio duration.
The caller sets all bounds.

| Option | Units | Range | Value in this run |
| --- | --- | --- | --- |
| `--minimum` | completed steps | 1 through maximum | 2 |
| `--slices` | maximum steps | 1–32 | 16 |
| `--budget-us` | microseconds | 1–1,000,000 | 22,000 |
| `--reserve` | frames held back | 0–2,880 | 1,920 |
| `--spike` | extra queries per burst tick | 0–2,048 | 1,024 |

The 1,920-frame reserve at 48 kHz leaves 40 ms of margin at the
start of a full 80 ms queue. It does not change queue capacity or
raise the target. If two steps already exceed the budget, audio waits
for both to complete. Browser timing starts after the prior worklet
synchronization and refill. The queue can drain while a report travels
back to the producer.

To vary actual load, ticks 48–51 in every 96-tick period run additional
Detour routes around the wall at 17 positions along the Z axis. Set
`--spike 0` to remove that work. The bursts leave the physics inputs,
route targets and retained corridors unchanged. Every trial compares
the same 18 solver values and verifies the same PCM and transient IDs.

Each host records its own terminal tick and increasing checkpoint ticks.
Replay uses only those ticks to decide when to yield. The browser check
requires zero calls to the scheduling clock during replay. The sink
still consumes audio asynchronously. Expect identical solver outputs
and checkpoint order on a matching build, with potentially different
queue depth, gaps and timings. Replay neither restores a world nor
records the audio clock.

The `lockgate_timed` export accepts five unsigned words (minimum,
maximum, reserve, budget, spike). Append the terminal tick and unpadded
checkpoint ticks to request replay. The 1,000-word output holds the
terminal tick first, then checkpoints and zero padding. The hosts stage
the schedule and metrics privately. The test checks cancellation with
untouched output buffers, rejects malformed schedules, and compares the
replayed ticks and solver values. The harness replaces checkpoints.json
only after all trials pass. Preserve the file before starting another
recording if needed.

For the recorded 200-body case run
`python3 examples/lockgate/load.py --replay examples/lockgate/checkpoints-200.json`.
This captures the last guided schedules from the following experiment
with Blood 0.0.25 on Linux x86-64 and Chromium 156. The harness also
checks host-specific physics outputs. Re-record after intentional
simulation changes.

Across three trials per mode, each native job performed 37,774 agent
route updates and 20,480 extra wall probes. Each Chromium job performed
42,408 updates and 26,624 probes. Throughput counts agent updates per
second of full job time, including probes and checkpoint overhead.
The table reports medians except for the worst uninterrupted batch
and individual missing-frame counts. Queued ms estimates producer depth
after submission. It excludes hardware latency.

| Host | Mode | Checks | Job ms | Agent updates/s | Worst batch ms | Queued ms | Missing frames |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| SDL disk | Fixed | 32 | 920 | 41,057 | 126 | 129 | 0 / 0 / 0 |
| SDL disk | Guided | 55 | 1,037 | 36,425 | 142 | 74 | 2,880 / 0 / 0 |
| SDL disk | Replay | 55 | 952 | 39,693 | 115 | 103 | 0 / 832 / 0 |
| Chromium | Fixed | 39 | 1,929 | 21,984 | 182 | 122 | 3,840 / 448 / 0 |
| Chromium | Guided | 102 | 2,084 | 20,353 | 119 | 74 | 0 / 0 / 0 |
| Chromium | Replay | 102 | 1,848 | 22,951 | 42 | 100 | 0 / 0 / 0 |

Guided intervals ranged from 2 to 16 ticks on both hosts. They lowered
median queue depth and throughput. The fixed native runs provided more
headroom and had fewer missed frames. The guided Chromium runs had
fewer missed frames. Even with a 22 ms budget, the longest measured
guided batch took 142 ms. Treat this as a scheduling hint. A smaller
reserve, a larger minimum, thread contention or an unexpectedly expensive
step can exhaust the available audio. A separate replay from the checked-in
file during a concurrent crowd test reproduced all checkpoints and solver
outputs but missed 1,984 frames in Chromium.

## Isolating an indivisible simulation step

After `examples/lockgate/build.sh`, run

```sh
python3 examples/lockgate/load.py --isolate 65536 --slices 16 --budget-us 22000 --bodies 200 --repeat 3
```

`--isolate` replaces the normal four-tick bursts with one expensive tick.
Choose 2,049–131,072 additional wall-detour searches at tick 48. No
checkpoint can split this work. The harness alternates the order of two
runs with identical admission, physics, paths, PCM and queue limits.

* **Guided** runs the solver on the PCM producer thread. Its checkpoints
  use the same minimum, maximum, reserve and time budget described above.
* **Worker** dispatches the full independent simulation after submission
  of block 17. A Linux child receives a single byte through a private pipe.
  Chromium runs a module worker with local imports staged by the build
  because workers lack the page import map. Each has its own Blood
  instance, Rapier world and Detour mesh. The producer keeps servicing
  SDL or the AudioWorklet with the existing adaptive policy.

By default each worker takes one request and returns 18 floats. Solver
handles and PCM stay local. The harness checks the entire summary against
the guided run on the same host. It also terminates a job on the start
acknowledgment and checks for no published result before a fresh run.
Forced cancellation relies on process or worker teardown. Keep external
resources such as audio devices in the parent. This is suitable for a
self-contained job whose output the caller can wait for. A simulation
requiring synchronous per-tick input would need another handoff design.

Linux x86-64 SDL disk and headless Chromium 156 with a silent sink gave
these results. Values are medians of three runs except the individual
silence counts. Queue depth is sampled after each submission. Throughput
counts the original route queries over job duration including the extra
65,536 probes in elapsed time. Setup measures worker launch to readiness
separately. Playback plus job measures wall time from the producer start
until both finish, excluding setup.

| Host | Mode | Mean queue ms | Setup ms | Job ms | Routes/s | Playback plus job ms | Inserted silent frames |
|---|---|---:|---:|---:|---:|---:|---|
| Linux | Guided | 102 | — | 1,226 | 30,810 | 3,078 | 8,832 / 6,272 / 4,736 |
| Linux | Worker | 75 | 63 | 1,131 | 33,399 | 2,916 | 0 / 0 / 0 |
| Chromium | Guided | 103 | — | 2,505 | 16,933 | 3,826 | 36,480 / 30,720 / 32,640 |
| Chromium | Worker | 79 | 179 | 2,841 | 14,929 | 3,115 | 0 / 0 / 0 |

All 144,000 source frames including the short transients matched in order
in every run. The browser worker ran the simulation more slowly while the
producer stayed responsive. Isolation costs an extra runtime and still
competes for CPU. These virtual sinks measure software queue behavior.
Physical latency and deadlines under other machine loads remain untested.

### Reusing one browser worker

Run the same comparison with a retained worker alongside a fresh worker
and the guided baseline. The Linux half still uses the one-job child.

```sh
python3 examples/lockgate/load.py --isolate 65536 --reuse --slices 16 --budget-us 22000 --bodies 200 --repeat 4
```

From a module served beside the built sample, keep a session for as long
as its mesh and solver are useful. The application decides when to issue
the next request. For example, pass an AbortController's signal to this
function.

```js
import {createJobs} from "./jobs.mjs";

async function simulate(signal, publish) {
  const session = createJobs();
  try {
    for (const count of [50, 100, 200]) {
      const request = await session.prepare({count, spike: 65536, signal});
      const result = await request.start();
      if (result.cancelled) break;
      if (result.error) throw Error(result.error);
      publish(result.id, result.summary);
    }
  } finally {
    session.close();
  }
}
```

- `prepare` reserves the sole slot including startup. Overlap rejects
  with `Busy`. There is no waiting list. Dispatch once or call
  `request.abort()` to release the reservation. Each reservation has a
  monotonically increasing ID within its session.
- The worker holds a baked mesh and a single 42-float scratch area. Each
  job opens its own world and releases its paths. A successful response
  transfers a copy of the final summary. Errors during startup reject
  preparation. After dispatch, errors and cancellations resolve without
  a summary. A 15-second watchdog runs from reservation through execution.
- Abort, failure or timeout terminates that worker. The next preparation
  starts a fresh one. Closing the session is final and idempotent.
  `session.stats()` reports launches, retirements, ignored stale messages,
  the current request ID and closed state.
- The browser preflight in `check-jobs.mjs` exercises overlaps, abort on
  start, a rejected solver call, a short result, stale deliveries across
  workers and inside the same worker, restart and close before dispatch.
  Every successful run must reproduce all 18 guided metrics on its host.

On Linux x86-64 and Chromium 156, the command above gave the following
medians. Each row lists all observed gap frame counts. Setup covers
reservation through readiness, so it includes startup only on cold calls.
Solver time excludes setup. These are per-run route rates and timings,
summarized independently.

| Mode | Setup ms | Job ms | Routes/s | Mean queue ms | Inserted silent frames |
|---|---:|---:|---:|---:|---|
| Linux guided | — | 1,175 | 32,195 | 103 | 8,256 / 6,272 / 5,248 / 8,320 |
| Linux child | 82 | 1,369 | 27,986 | 75 | 0 / 0 / 0 / 0 |
| Chromium guided | — | 3,403 | 12,540 | 104 | 44,160 / 68,608 / 34,496 / 43,136 |
| Chromium fresh | 199 | 3,345 | 12,983 | 79 | 0 / 0 / 0 / 64 |
| Retained first call | 195 | 3,596 | 11,792 | 79 | 0 |
| Retained warm calls | 0.3 | 2,830 | 14,984 | 79 | 0 / 0 / 0 |

The retained session launched and retired one worker. After each of its
four jobs the linear memory capacities were 1.125 MiB for Blood, 2 MiB
for Rapier and 64 MiB for Recast. These measurements exclude the steering
kernel, browser heap and process overhead. They cannot establish leak
freedom. The fourth fresh worker run inserted 64 silent frames despite
isolation. All source frames still matched in order. Scheduling, CPU
contention and runtime warmup vary between trials.

### Mixed route and topology soak

After building Lockgate, run
`python3 examples/lockgate/soak.py --cycles 8`. Use Chromium and
Playwright as for the load tests. Allow several minutes. The script runs
a six-job baseline on fresh workers and then eight cycles on a retained
session. One extra topology job is cancelled at its start acknowledgment
halfway through. The next request starts a replacement worker.

Each cycle alternates two kinds of job in the order 50, 200, 100, 50,
200, 100 bodies. The route jobs add 16,384 Detour searches at one tick.
For a topology job use `session.prepare({count: 200, topology: true})`
without a spike. This selects the selective barrier workload with a
four-route budget. A closure and a reopening each rebuild one tile.
The worker reads the latest mesh key for each dispatch and transfers 42
floats only on success. A route job still returns 18. The same worker
can handle both shapes.

Native runs every case twice. Chromium checks each retained result
against its fresh counterpart. The comparison excludes only the two
rebuild durations. The script validates arrivals, route counts, stale
handle accounting, replacement tile counts and the detour probe. Cross-host
checks allow floating-point trajectories to diverge. Each completed
browser job gets a separate 144,000-frame stream. The worklet verifies
source frame order, transients and any intervening silence on a virtual
sink. This exercises repeated stream creation and teardown.

Chromium DevTools Protocol samples the job worker before and after
requesting garbage collection at cycle boundaries. These probes occur
outside playback. Collection changes future heap behavior. WASM values
are linear memory capacities sampled after each job. Neither measure
covers whole-process resident memory. Throughput counts ordinary route
queries divided by elapsed solver time, including time spent on spike
probes and topology edits. Warm-only samples omit the first 50-body job
on each worker, so use the full retained set for the same case mix.

An initial run with one new page engine per stream failed on stream 40
when Chromium could not allocate another WASM memory. The retained job
worker was still within its prior linear memory capacity. The repeated
isolated trials now use `createProducer()` from `load.mjs`. One page
engine and fixed scratch buffers serve sequential `producer.play(batch)`
calls. Finish each stream before starting another or calling
`producer.close()`. Page heap and linear memory are sampled separately
without forcing garbage collection on the page.

If an application wants a shorter worker lifetime, call
`session.recycle()` between jobs. It returns true only when it retires
an idle worker. A busy session keeps its reservation and result. The next
job incurs cold startup and continues the existing ID sequence. No automatic
retirement threshold is imposed.

#### Chromium 156 results

On Linux x86-64 the eight-cycle source kit run completed 54 streams.
All 7,776,000 source frames matched. One 100-body route job had a gap of
448 frames (9.33 ms). A separate two-cycle repository run inserted 384
frames. These runs shared CPU with other builds and tests. The fresh
baseline ran first, so the throughput difference also reflects changes
in load and runtime warmup.

| Worker | Jobs | Median setup ms | Route queries/s | Inserted frames |
|---|---:|---:|---:|---:|
| Fresh | 6 | 198.85 | 13,262 | 0 |
| Retained, first after launch | 2 | 458.15 | 11,516 | 0 |
| Retained, warm | 46 | 0.10 | 17,788 | 448 |
| Retained, all | 48 | 0.10 | 17,665 | 448 |

Worker Blood and Recast capacities stayed at 1.125 and 64 MiB. Rapier
grew from 1.3125 to 2.125 MiB on the first 200-body topology job and
stayed there until retirement. Worker JavaScript heap used after collection
grew from 2.590 MB after six jobs to 2.649 MB after 24. After cancellation
the replacement went from 2.588 to 2.645 MB over the same interval. The
last baseline worker used 2.457 MB after one job. This shows modest
continued growth, with no evidence of a long-term plateau for that heap.

Reusing the page engine alone still left page backing storage at 63.85 MB
by stream 54. The producer now also retains one immutable PCM and motion
fixture and closes the monitor port. Backing storage stayed within
2.79–2.80 MB at all nine checkpoints. Unforced page JavaScript heap used
ranged from 4.14 to 8.97 MB and capacity reached 19.07 MB. Both retained
workers were retired, with no pending requests at shutdown. All audio
measurements use a silent browser sink.

#### Running with the source kit

Select navigation, physics, Blood audio and the SDL adapter directly
from a host-enabled kit with the native roots. Copy only the application
from the matching checkout. The normal Lockgate compiler and host prerequisites
still apply. Set `BLOOD` to an absolute compiler path for the new tree.

```sh
stage=$(mktemp -d)
python3 scripts/sdk.py "$stage/kit.tar.gz" --with-hosts
python3 scripts/sdk.py "$stage/kit.tar.gz" --install "$stage/sdk" \
    --package bloodsport.audio --package bloodsport.nav --package nav_web --package physics \
    --package audio_sdl --package platform_native
python3 scripts/sdk.py "$stage/kit.tar.gz" --audit "$stage/sdk" \
    --package bloodsport.audio --package bloodsport.nav --package nav_web --package physics \
    --package audio_sdl --package platform_native
mkdir -p "$stage/sdk/examples"
cp -r examples/lockgate "$stage/sdk/examples/"
cd "$stage/sdk"
sh examples/lockgate/build.sh
python3 examples/lockgate/soak.py --cycles 2
```

### Worker heap snapshots

With the sample built, run
`python3 examples/lockgate/worker_heap.py --limit 96`. It runs the same
50-body selective topology job 96 times, requests idle recycling, then
runs it another 96 times. Choose a lower limit to trade more frequent
startup for a shorter retention window. Both workers must disappear
from Chromium's target list after termination. The test checks that the
replacement has a distinct target, request IDs continue, and all solver
outputs except wall-clock timings match.

At jobs 2, 12, 24, 48 and 96, the script samples worker heap usage,
requests GC and samples again. It then collects a heap snapshot via
CDP. The script discards the raw snapshot after counting wrappers and
summing shallow node sizes. A size delta includes all nodes in a group.
It does not establish a retaining path or measure total process memory.

Before cleanup, snapshots between jobs 2 and 96 on Chromium 156 showed
564 additional rcConfig wrappers and 376 each of RecastCalcGridSizeResult
and dtNavMeshParams. Fixing generator ownership alone left an additional
1,512 dtLink wrappers and 1,022 dtMeshTile wrappers in a repeat. The
pinned WebIDL runtime caches JS views by address. The private job worker
now drops those cache references after the solver has released all job
paths. This requires exclusive ownership of the runtime. Applications
sharing a Recast instance or retaining views across jobs must avoid
evicting these entries.

After both fixes the three owned types were absent at every sample.
The eleven observed view types had at most one wrapper each, including
address-zero sentinels. Engine heap readings after GC were as follows.

| Worker | JS used at job 2 | JS used at job 96 | JS capacity at job 96 | Backing storage at each sample |
|---|---:|---:|---:|---:|
| Initial | 2,574,300 B | 2,664,704 B | 3,862,528 B | 1,539,642 B |
| Replacement | 2,567,208 B | 2,658,052 B | 3,862,528 B | 1,539,642 B |

The first worker still showed about 68 KB of additional shallow size in
the code category. Some growth remains. Fixed WASM capacities (1.125,
1.3125 and 64 MiB) describe reserved linear memory across jobs. These
measurements cannot prove leak freedom or immediate OS reclamation.
For a bounded lifetime, count successful jobs in the caller and request
`session.recycle()` after the chosen limit and before reserving the next
job. The profiler uses this policy explicitly. Cancellation and failures
already retire their worker.

### Attributing gaps under producer contention

Run `python3 examples/lockgate/soak.py --cycles 4 --stall-ms 110`.
The six fresh-worker jobs establish an unstressed reference. In each
retained stream the page runs five bursts of eight-body Rapier/Detour
simulations and canvas drawing, independently of the worker. Each burst
finishes its last simulation after reaching the requested wall duration.
The harness alternates cycles of ordinary adaptive buffering and explicit
advance cover for the five known bursts. Choose 0–200 ms. Zero disables
the extra load. The test keeps the same 7,680-frame ceiling.

The monitor counts inserted frames at each exact source block boundary.
Each burst records the last queued block, estimated queue depth, elapsed
wall time, completed simulations and the advance of the audio context
clock in frames. `silence` counts frames inserted at that burst's last
submission boundary. The harness reports gaps elsewhere separately.
The page sees consumption acknowledgments asynchronously and the audio
clock updates in quanta. The difference between elapsed frames and
reported queue depth only estimates exposure to a gap. Boundary matching
does not identify OS scheduling delays or prove the cause of unrelated
misses.

Chromium 156, Linux x86-64, silent sink, 110 ms requested bursts.
Each policy served 12 streams with the same six-case mix twice.

| Policy | Median burst ms | Median queue at burst ms | Mean submission depth ms | Burst boundaries with gaps | Inserted frames |
|---|---:|---:|---:|---:|---:|
| Adaptive | 120.85 | 120 | 125.27 | 21 / 60 | 37,632 |
| Adaptive with advance cover | 116.55 | 140 | 86.50 | 2 / 60 | 1,408 |

All 39,040 inserted frames in stressed streams occurred at burst
boundaries. In 17 bursts the audio clock advanced farther than the
reported queue and all 17 had gaps. Six more gaps occurred even without
that signal. Advance cover raised the queue ahead of each burst but
allowed lower average depth over the full run. This policy needs advance
knowledge of a heavy task. The six unstressed fresh streams separately
inserted 1,920 frames. Their cause was unresolved. All 4,320,000 source
frames across both groups matched in order. This virtual output test
does not measure physical latency or establish real-time guarantees.

### Block timing

Build Lockgate, then run these two tests with Chromium and Playwright.
Omit `--raw` for compact JSON lines with only the event details.

```sh
python3 examples/lockgate/timing.py --repeat 6 --raw
python3 examples/lockgate/timing.py --fresh --repeat 3 --raw
```

The first command alternates trial order on one retained worker with
200 bodies and 16,384 additional Detour searches. The second repeats
the six fresh-worker cases from the mixed soak. Each stream records
150 blocks and up to 100 long-task entries. A separate worklet compares
both PCM channels and counts inserted silence at each block boundary.
Every first-consumption timestamp must reproduce the corresponding
monitor count. See [the adapter](../../backends/audio-web/README.md#optional-block-timing-and-late-acknowledgments)
for reset, overflow and clock semantics.

For each gap the reference frame is the end of the preceding block.
`enqueueLate`, `postedLate` and `arrivalLate` are signed frame offsets
from that reference. Positive enqueue offsets indicate a producer already
behind. An on-time enqueue followed by a positive arrival offset places
the boundary crossing during submission or message delivery. Clock
granularity limits finer attribution. Compare `wallIntervalMs` with
`contextIntervalFrames / 48` at 48 kHz. `longTask` means a reported
page task overlapped the interval between enqueues. Its absence cannot
rule out scheduler delays, short tasks, or work in a different thread.

Results on Linux and Chromium 156 with a silent sink, six streams per row.
The floor is the initial and minimum queue depth. All trials kept the
160 ms cap. Catch-up allows up to 1,920 extra frames after delayed
reports. Advance cover anticipates the five requested 110 ms bursts.

| Floor | Page bursts | Policy | Mean queue ms | Gaps | Inserted frames |
|---|---|---|---:|---:|---:|
| 80 ms | No | Adaptive | 78.55 | 0 | 0 |
| 40 ms | No | Adaptive | 53.03 | 3 | 2,240 |
| 40 ms | No | Catch-up | 46.09 | 2 | 1,024 |
| 80 ms | Yes | Adaptive | 126.49 | 12 | 18,048 |
| 80 ms | Yes | Catch-up | 129.27 | 11 | 20,224 |
| 80 ms | Yes | Advance cover | 86.42 | 1 | 576 |

Of the five gaps without injected bursts, three blocks were already late
at enqueue and two began posting exactly at the deadline. One reached the
worklet 512 frames after an on-time post. Another had 193.7 ms between
enqueue samples while the context advanced only 1,536 frames (32 ms).
No long task was reported during those five intervals. All 24 gaps with
injected bursts had late enqueues and overlapped long tasks. The monitor
verified 5,184,000 original frames with zero missing or reordered samples.
No arrival preceded its enqueue on the sampled context clock.

An earlier trace showed a delayed report indicating 4,800 pending frames
when the context had already advanced 5,248 frames past the last
acknowledgment. After a single refill, a second gap followed. The optional
catch-up hint addresses that recovery case. It cannot undo a missed
deadline. It missed more frames during the deliberate bursts in this run.
For predictable work, the advance policy had fewer misses.

The separate fresh-worker comparison ran 18 streams at an 80 ms floor
without deliberate bursts. All 2,592,000 frames matched with no gaps.
It did not reproduce the earlier 1,920-frame observation. The previous
run had no transport timestamps, so its specific cause remains unknown.
These tests measure software timing on a shared host. They provide no
physical output latency or real-time guarantees.

### Isolating the PCM producer

Run `python3 examples/lockgate/isolation.py --repeat 4` after the build.
Every stream starts a fresh 200-body simulation worker with 16,384
additional Detour searches. Each result must match all 18 fields of the
saved browser replay. Order alternates between pumping on the page
and starting a second dedicated worker. Both use the same 960-frame
producer, fixed queue cap and silent AudioContext. The worker gets a
copy of the native clip once. It assembles each stereo block on demand,
inserting single-frame transients and a unique right-channel sequence
number. A separate audio worklet compares the output to the Python
reference. This tests streaming a resident asset. It does not include
network decoding or a live simulation-to-mixer control feed.

Each stream schedules a distinct 960-frame block in the future, cancels
it while waiting for room, checks the discard count and restarts. During
stressed runs, submissions 25, 49, 73, 97 and 121 trigger synchronous
Rapier, navigation and canvas work on the page for at least 110 ms each.
The worker sends six progress messages including the simulation launch.
Only PCM and consumption reports travel directly between producer and
worklet. The page can receive a progress message later than submission.

Linux, Chromium 156, four three-second streams per row. Queue is mean
reserved time immediately after a push, including in-flight blocks.
Elapsed time starts before launching the PCM producer and ends after
both playback and the simulation complete. It excludes simulation
worker setup. Silence is the sum of inserted frames across four runs.

| Cap | Bursts | Producer | Queue ms | Mean elapsed ms | Runs with gaps | Silence frames |
|---|---|---|---:|---:|---:|---:|
| 40 ms | No | Page | 39.21 | 3083 | 2 | 960 |
| 40 ms | No | Worker | 39.21 | 3069 | 1 | 512 |
| 80 ms | No | Page | 78.55 | 3067 | 0 | 0 |
| 80 ms | No | Worker | 78.55 | 3083 | 0 | 0 |
| 40 ms | Yes | Page | 39.21 | 3494 | 4 | 82,048 |
| 40 ms | Yes | Worker | 39.21 | 3075 | 1 | 64 |
| 80 ms | Yes | Page | 78.55 | 3293 | 4 | 44,032 |
| 80 ms | Yes | Worker | 78.55 | 3060 | 0 | 0 |

The installed build at `4710b7e` matched all 4,608,000 source frames,
including transients, in order. The 40 ms worker still missed 64 frames
(1.33 ms) under injected load and 512 frames without deliberate stalls.
The 80 ms worker had no observed misses at the cost of another 39.34 ms
of mean reservations. These are software queue measurements. Actual
render backlog can be smaller when acknowledgements are delayed.
Thread contention and late page controls remain possible. This test
does not establish a physical output latency or a scheduling guarantee.

Run `python3 examples/audio/browser.py` after `sh examples/audio/run.sh`
in the checkout for a sample-exact mid-block seek. Chromium renders
384 frames, resets the worker queue, discards 640 and resumes immediately
with the replacement PCM. See [worker ownership and shutdown](../../backends/audio-web/README.md#producing-pcm-in-a-dedicated-worker).

### Sending simulation controls to the PCM worker

Run `python3 examples/lockgate/controls.py --repeat 4` after the build.
This headless experiment uses the same page and worker ownership API
as the [fixed queue test](#isolating-the-pcm-producer). The live control
policy lives entirely in the example. It does not change the queue
defaults or the interactive player's controls.

- The PCM worker announces each ten-tick boundary once consumption
  reports cover it. The page advances the live four-body Rapier and
  Detour simulation in batches of ten 20 ms steps. At each boundary it
  selects a body and posts its measured X/Z position, a volume of 1 or
  0.5, and a one-sample transient. This test uses a resident mono channel
  from the native gravel fixture. It computes stereo gains in the worker
  with Blood's `gain_at` and the pinned equal-power pan function. The
  live solver's own normal mix is unused. A fresh 200-body job runs in
  parallel and must match all 18 saved browser values.
- Each update carries the application tick and an absolute source frame
  in the current generation. Odd updates target three ticks plus 137
  samples ahead (62.85 ms). Even updates target six ticks plus 137
  samples (122.85 ms). Every third update in a stressed stream waits
  for at least 110 ms of page canvas work before posting. The target
  stays fixed. This clock follows consumed source frames, excluding
  underrun silence.
- The page reserves four outstanding slots including messages in flight.
  A fifth send returns false. The worker sorts by target and rejects
  collisions at the same writable frame. Each stream first resets four
  queued commands and 960 scheduled PCM frames, then rejects a stale
  generation. See `examples/audio/stream.mjs` for a mid-block seek.
- `cursor` is the first frame still writable when a command arrives.
  `next` moves late updates to that frame. `drop` leaves both position
  and level unchanged and emits no click. For accepted changes the
  worker splits its 960-frame output at the applied sample and returns
  the credit after the whole block enters the PCM queue. Receipt means
  submission, so use the monitor for the actual rendered sample.

The silent worklet captures both channels plus absolute context frame
numbers for 144,000 source frames. A small signed diagnostic floor
distinguishes source audio from underrun zeros. The 0.625 click retains
headroom for the pan law's maximum gain of approximately 1.414. The
test detects transients above 0.4 in either channel. Each reported
`onsets` pair gives the source frame and render offset from the first
source frame. The latter must equal the applied frame plus preceding
silence. Python independently checks the policy against the received
cursor and replays the accepted control values through native Blood in
spans of at most 701 frames. It compares the captured PCM byte for byte
after accounting for silence. Native and browser motion are compared
separately, since physics differences can change a spatial gain.

On Linux with Chromium 156, four streams per row produced 48 control
requests. Exact and moved count applied source positions. Worst onset
is the maximum detected render offset beyond the requested target,
including preceding underrun silence. Dropped requests have no onset.

| Page stalls | Cap | Policy | Exact | Moved | Dropped | Worst onset excess ms | Inserted frames |
|---|---|---|---:|---:|---:|---:|---:|
| None | 40 ms | next | 48 | 0 | 0 | 10.67 | 2,944 |
| None | 80 ms | next | 24 | 24 | 0 | 37.15 | 0 |
| None | 40 ms | drop | 47 | 0 | 1 | 0 | 0 |
| None | 80 ms | drop | 24 | 0 | 24 | 0 | 0 |
| 110 ms | 40 ms | next | 32 | 16 | 0 | 77.15 | 0 |
| 110 ms | 80 ms | next | 16 | 32 | 0 | 117.15 | 0 |
| 110 ms | 40 ms | drop | 32 | 0 | 16 | 0 | 0 |
| 110 ms | 80 ms | drop | 16 | 0 | 32 | 0 | 0 |

All 311 applied clicks matched their predicted render offsets. All
4,608,000 source frames matched native replay. The 80 ms queue had
already committed the 62.85 ms target before receiving each short-lead
update. The 40 ms queue allowed more changes but exposed scheduling
gaps. The unstressed runs still performed real simulation and rendering.
The 2,944 inserted frames were spread across streams, including silence
after the last click. Zero gaps during the deliberate stalls do not
guarantee gapless playback. Use a longer lead for predictable cues.
For unpredictable cues the application chooses how much backlog and
lateness to tolerate. These offsets exclude device and speaker latency.

### Comparing transient routes

Run `python3 examples/lockgate/controls.py --lanes --repeat 2` after
the build. This uses the same live simulation, reference clock and lead
times as the previous experiment. A three-frame stereo cue is now
additive on the application master. Position and volume still travel
to the PCM worker. The page independently requests a transient with
the same target and late policy. That cue can play even if the worker
has already committed the spatial mix and drops the spatial update.

In the direct arm, four [transient slots](../../backends/audio-web/README.md#optional-transient-lane)
let the worklet mix into already buffered audio. In the buffered arm
the lane is disabled and the application routes synchronous refusal
to the worker. The worker never repeats an accepted direct cue. The
monitor checks onset count and position, including inserted silence.
Native Blood replays each spatial command and then adds each applied
cue to the result. This fixture places its buffered cues wholly inside
a block. Direct clips may span render quanta. The first channel
deliberately reaches unity before addition to exercise saturation.

Linux, Chromium 156 with a silent sink. Four streams per row combine
two `next` runs and two `drop` runs in alternating route order. Each row
has 48 cue targets. Source hits count cues at the requested source frame.
Render hits also require zero accumulated gap delay at that frame.
Mean and worst excess compare the detected render onset to the caller
target in ms, excluding dropped cues. The last column totals inserted
stereo frames.

| Page stalls | Cap | Route | Source hits | Render hits | Drops | Mean ms | Worst ms | Silence |
|---|---|---|---:|---:|---:|---:|---:|---:|
| None | 40 ms | Buffered | 47 | 34 | 0 | 2.94 | 48.00 | 3,136 |
| None | 40 ms | Direct | 48 | 33 | 0 | 2.17 | 29.33 | 1,472 |
| None | 80 ms | Buffered | 24 | 24 | 12 | 5.72 | 17.15 | 0 |
| None | 80 ms | Direct | 48 | 48 | 0 | 0 | 0 | 0 |
| 110 ms | 40 ms | Buffered | 32 | 28 | 8 | 10.50 | 77.15 | 1,536 |
| 110 ms | 40 ms | Direct | 40 | 28 | 4 | 10.68 | 75.81 | 1,472 |
| 110 ms | 80 ms | Buffered | 16 | 16 | 16 | 27.32 | 117.15 | 0 |
| 110 ms | 80 ms | Direct | 40 | 40 | 4 | 4.53 | 57.15 | 0 |

All 4,608,000 source frames matched native replay, including 138 clipped
channel samples. All 340 detected cues matched their predicted onsets
and 44 were dropped. At 80 ms under stalls, the direct path recovered
24 render deadlines. At 40 ms it improved source placement but left
the same render hit count under stalls. A source-relative cue cannot
recover time lost to underruns, or arrive before the page posts it.
These shared-host comparisons measure software output, with no physical
device latency or timing guarantee.

### Cue clocks during source starvation

After building, run `python3 examples/lockgate/clocks.py --repeat 8`.
The [Web Audio transient API](../../backends/audio-web/README.md#optional-transient-lane)
lets each cue use consumed source frames or absolute context frames.
The test schedules both clocks on one output with the same nominal
target, 137 frames into the second PCM block.

The worker primes a 40 or 80 ms queue and waits for the first block to
drain completely. It then withholds the second block for a requested
110 ms. Worker wakeups and acknowledgement delays can extend that wait.
A concurrent 200-body job must match its saved simulation result.
A second worklet records every stereo frame from 256 frames before
source start, preserving underrun zeros. Python checks the right-channel
sequence and the native gravel samples, inserts the measured source
gap, and replays the cue mix through native Blood. Each whole capture
must match byte for byte. The test independently detects all four
transient onsets in PCM and compares them with the reported absolute
`renderFrame` values.

The source starts 33 samples inside a render quantum. The context cue
preceding it by 129 frames tests pre-roll. The two clock targets then
separate during the underrun. The source cue waits for data and the
context cue plays over silence. A final context cue 38,400 frames past
the nominal end verifies that the live graph still renders after source
drain. The queue's underrun count tracks missing source frames even when
a notification is playing.

Linux, Chromium 156, silent sink, eight streams per depth. Delay is the
detected onset minus the shared nominal target on the render timeline.

| Depth | Context delay | Source delay range | Mean source delay |
|---|---:|---:|---:|
| 40 ms | 0 frames | 4,831–6,111 frames | 117.98 ms |
| 80 ms | 0 frames | 5,215–6,239 frames | 118.31 ms |

All 64 detected onsets matched their predicted render frames. The
860,160 recorded stereo frames matched native replay, including zeros.
Each source cue was exact in source time and shifted in the recording by
precisely the measured underrun. The worker timeout uses wall time.
Elapsed context frames can correspond to more or less than 110 ms
while the host schedules each thread. Both queues were deliberately
emptied first, so this test measures clock semantics, not underrun
prevention. It makes no claim about hardware latency.

The offline test in `examples/audio/stream.mjs` also overlaps the two
clocks across an unaligned start, then resets after 225 samples of an
active cue. It checks cancellation, generation rejection, shared IDs,
late drop and next-frame admission, and playback past final drain.

## What the caller controls

- simulation.blood.in is shared between builds. The only substitution
  selects native or browser services in the effect list. Native and
  browser route helpers translate the package APIs to a waypoint.
  Both use the same triangle recipe, wall, endpoint IDs and steer settings.
- At 50 Hz the app reads a snapshot of every body before issuing velocity
  commands. It projects the actual XZ positions into retained ground
  corridors and blends desired and Detour avoidance velocities. Rapier
  integrates gravity and collision response in two substeps. The app
  preserves vertical velocity. It never writes a body's simulated position.
- A permanent wall at X 5–7 and Z 3–7 exists in both systems. A separate
  physical gate at X 11 opens after 285 ticks. It is intentionally absent
  from the navigation mesh to exercise progress blocked by physics.
  The caller gives the leading body access to the bridge. Others wait at
  staggered positions. This prevents all four from crowding the entry.
- The ground mesh stops at the channel. The app switches to direct driving
  near the oriented departure of link 71, holding the corridor there while
  the physical ball moves across the span. Only after observing arrival
  at the far end does it acknowledge the link and resume ground following.
  Acknowledgement moves only the navigation cursor. It cannot teleport a ball.
- sound.blood turns measured speed into rolling noise, changes damping on
  the bridge and adds an impact at gate contact onset. Four independent
  SpatialSend states route into one SpatialBus with a filtered direct
  signal and an echo send. Distance and listener orientation control stereo
  gain. The 48 kHz renderer emits 960 frames per physics tick. The sound
  design is illustrative and uses no external samples.

## Measurements and checks

A 20-second replay produced 2,650 corridor queries, 600 queries with extra
turns and 212 steering changes larger than 0.2 m/s in summed absolute XZ
components. The run recorded 92 gate, 16 inter-body and 155 bridge contact
samples. These count touching pairs each tick, including sustained contact.
All four bodies crossed and arrived. The minimum center distance was
0.49990 m for 0.5 m diameter balls. Maximum sampled XZ difference between
a physical position and its ground projection was 0.00318 m.

One release run took 31.5 ms for native simulation and 154 ms for native
audio. Chromium 156 took 355 ms for simulation and 126 ms for audio in
one run. These totals include application and binding work, excluding
compilation, display and playback. They are offline throughput measurements.

The native test checks phase order, movement continuity, gate blocking
and sampled separation. The browser compares the full 20,000-float pose,
phase and contact trace, all ten metrics and 1,920,000 stereo samples.
In a paired run maximum trace difference was 1.91e-6 and maximum PCM
difference was 2.99e-8. Rendering the native trace through the browser
mixer matched exactly. Browser playback is checked through seeking and
remixing, without physical speaker verification.

In the original fixed 160 ms run, SDL disk output matched 960,000 stereo frames exactly
after 512 leading silent frames. Chromium consumed all 960,000 frames,
reported zero missed frames and reached 7,680 pending frames. Maximum
absolute difference against native scripted PCM was 1.40e-9. The Blood
WASM memory stayed at 1,703,936 bytes between ticks 4 and 999. This
excludes JS, the worklet and the other WASM modules. Time from reading
controls to queue submission, including simulation and mixing and
excluding backpressure and painting, measured 1.8 ms at the 95th
percentile and 49.3 ms maximum. A four-block browser run missed 384
frames on the same host. A second Start with manual controls opened the
gate at tick 15. The lead ball passed X 11 without gate contact before
Stop released the stream at tick 304.

With event-driven refill, the 80 ms Chromium trial averaged 79.22 ms
queued after submission and peaked at 3,840 frames, with zero misses and
maximum absolute PCM error 1.40e-9. A repeat after adding the crowd
benchmark averaged 85.19 ms and missed 128 frames before returning to
the initial 80 ms target. A 60 ms initial target averaged
63.89 ms but missed 1,280 frames. In the interactive test a deliberate
250 ms producer stall at tick 50 caused 8,640 missed frames. Starting at
40 ms, the target rose to 160 ms and fell to 120 ms by Stop. The 60 ms
native disk run matched all 960,000 frames. These are individual runs
under variable host load. Repeat with the commands above to assess local
scheduling. None of these times measure acoustic latency.

## Capsule clearance profiles

Run `sh examples/lockgate/build.sh` then `python3 examples/lockgate/clearance.py`.
The same 18 × 14 floor has three openings through a partition at X 8–10.
The direct gap is one unit wide. A second opening has a lintel at Y 1.75.
The far opening has unrestricted headroom. The app picks an upright capsule,
adds 0.06 to its radius and 0.03 to its full height for baking, and allows
0.125 climb. The voxel grid uses 0.125 horizontally and 0.0625 vertically
with 64-cell tiles. Change these choices in `clearance.blood` for other scales.

Blood edits a copy of one BSN1 recipe for each size before building a separate
mesh. The test compares recipe bytes against independent native cooking and
checks exact native/Chromium corner parity. Cost sums 3D corner distances
with uniform weights from (2, 4) to (16, 4) in XZ. Each body follows those
corners at up to two units/s with Rapier gravity and locked rotation, using
20 ms ticks and two substeps.

| Radius | Full height | Crossing Z | Cost | Ticks | Native ms | Chromium ms |
|---:|---:|---:|---:|---:|---:|---:|
| 0.2 | 1.4 | 4.00 | 14.000 | 350 | 15.45 | 30.5 |
| 0.2 | 2.1 | 4.00 | 14.000 | 350 | 12.85 | 28.8 |
| 0.6 | 1.4 | 6.87 | 15.344 | 383 | 16.25 | 38.0 |
| 0.6 | 2.1 | 10.87 | 20.431 | 510 | 13.30 | 31.0 |

These Linux timings are medians of five trials per size, one fresh bake plus
1,000 path queries per trial, excluding loading and physics. Native closes the
mesh each trial. Chromium releases the five meshes together after measurement.
The harness compares physical metrics within 0.001. All four arrived without
wall or lintel contacts and had floor support on all but one tick. Forcing
either wide body straight through the first gap produced 1,318 wall contact
pairs summed over 800 ticks. Sending the tall wide body along the short wide
route produced 649 ticks of lintel contact. None of those three controls
arrived. Validate physical fit, margins and any off-mesh links for your own
geometry and controller before sharing routes between bodies.

For both 0.2-radius profiles the harness also loads cells (0,0) and
(2,0) from the six-cell recipe. It requires the initial disconnected
query to fail, activates (1,0) with a one-cell budget and compares the
new path to the full bake. The measured Rapier drive for these profiles
uses the streamed corners. Timing columns above still cover full bakes.

## Off-mesh capsule sweeps

Run `python3 examples/lockgate/connector.py` after the Lockgate build.
Link 71 connects (13, 0.125, 5) to (17, 0.125, 5) in every case. A physical
frame at X 15 leaves a 0.90-wide gap below a beam at Y 1.80. Both interior
foot positions at X 14 and 16 are outside the frame. The middle sweep tests
the space between them. A snapshot of three fixed colliders and the
self-excluded dynamic body stays unchanged during the queries.

| Radius | Height | Interior foot Y | Straight attempt | Forced contact ticks |
|---:|---:|---:|---|---:|
| 0.20 | 1.40 | 0.125 | clear | 0 |
| 0.20 | 1.40 | 0.600 | beam | 34 |
| 0.20 | 2.10 | 0.125 | beam | 34 |
| 0.55 | 1.40 | 0.125 | side | 37 |

The app cancels on any hit before moving. With a second trajectory it
retires the rejected corridor, checks that stale acknowledgement fails,
replans from the same entry and tests a bypass at Z 7.2 in the same world.
The test also forces each rejected trajectory as a negative control.
Only clear crossings can advance to the final ground leg. The body moves
under velocity control in zero gravity for 50 ticks per segment at 20 ms
per tick. An endpoint error above 0.005 on any axis stops traversal. This
isolates shape clearance from support, gravity and jump mechanics.

In a Linux release run, all three retries finished in 150 ticks without
contact. Link IDs, endpoint X/Y, first hit travel, cast counts, contact ticks
and acknowledgements matched Chromium to 0.0001. Each retry took two casts
to reject and three to clear. Repeating each preflight 1,000 times for
measurement gave 4.75–11.95 ms native and 3.6–21.5 ms Chromium across
the three retry cases (median of five trials each). Each trial includes
journey setup, one Rapier world, 5,000 sweeps and one crossing. Native also
bakes the mesh while the browser reuses an adopted recipe. Collider count
affects query cost. Use one repetition for normal operation.

## Moving gate

Run `python3 examples/lockgate/moving.py` after the Lockgate build.
An upright dynamic capsule with radius 0.25 and height 1.5 crosses link 71
from X 13 to 17 at two units/s. Gravity is −9.81 and the controller preserves
vertical velocity. A kinematic box crosses X 15 along Z at 4, 8 or 16 units/s.
All three reach the centerline at one second. The caller supplies the actual
speed, predicted speed, forecast horizon and update interval independently.

The app checks the gate at its initial pose before stepping. Each scheduled
update then calls `World.sweep_moving` from the measured capsule center with
the gate as the only target. If advancing would hit, a second cast checks
holding still. A clear hold sets horizontal velocity to zero until the next
check. If neither option is clear, this experiment ends without acknowledging
the link. The app also withholds acknowledgement after any gate contact or
incorrect exit pose. The SDK imposes no response. The app caps each run at
180 ticks of 20 ms with four Rapier substeps each and at most 361 casts.

| Policy | Forecast | Check interval | Gate contact ticks at 4 / 8 / 16 | Completed |
|---|---:|---:|---:|---:|
| Initial static check only | full path | once | 13 / 9 / 7 | 0/3 |
| Treat gate as stationary | 400 ms | 20 ms | 1 / 1 / 1 | 0/3 |
| Short prediction | 60 ms | 20 ms | 0 / 0 / 0 | 0/3 |
| Sparse prediction | 400 ms | 500 ms | 0 / 3 / 2 | 1/3 |
| Periodic prediction | 400 ms | 100 ms | 0 / 0 / 0 | 3/3 |
| Every tick | 400 ms | 20 ms | 0 / 0 / 0 | 3/3 |

With a 60 ms horizon the controller discovered that even holding still
would become unsafe. Those runs stop before the predicted impact. A longer
horizon gave enough lead time to wait earlier. Every-tick checks waited
14, 12 and 11 ticks, using 129, 125 and 123 casts respectively. Periodic
checks waited 15 ticks and took 27 casts at each speed. Floor contact was
present every tick. The minimum sampled horizontal gap was 0.0275 units
for every-tick checks and 0.064–0.177 for periodic checks.

Each sweep tests continuous linear relative translation over its forecast.
Sampling capsule and gate positions after a tick measures the gap only at
that instant. Gaps between forecasts, incorrect predictions, acceleration,
rotation, other colliders and limited braking can invalidate the result.
The sample can change horizontal velocity immediately and assumes a level
floor. These timings and choices apply only to this fixture.

Median full-run times from seven Linux trials per case, shown as ranges
across gate speeds, were as follows.

| Policy | Native ms | Chromium ms |
|---|---:|---:|
| Initial static check only | 5.25–9.48 | 2.5–6.6 |
| Periodic prediction | 6.49–9.86 | 2.3–2.9 |
| Every tick | 6.15–8.03 | 2.5–3.2 |

The test requires exact repeats of all twelve metrics on each backend and
cross-backend agreement within 0.001. Costs include route setup, physics
and all casts. Native bakes each mesh and Chromium reuses one adopted mesh.
Tick and collision counts differ by case, so these timings cannot isolate
the marginal cost of a sweep.

## Braking and recovery

Run `python3 examples/lockgate/braking.py` after the Lockgate build.
The moving-gate fixture starts the box at Z 2. It travels at 1 unit/s,
accelerates abruptly to 4 at tick 20, stops across the crossing at tick
53 and resumes at 3 at tick 90. The caller samples the current gate
velocity and extrapolates it for each forecast. The dynamic capsule enters
at its cruise speed. Gravity and floor contact stay active throughout.

On a predicted collision the app retires the corridor, verifies that stale
acknowledgement fails and applies bounded braking. Cancellation ends the
trial at rest. Recovery instead reverses to the original entry, waits for
an observation of the departing gate beyond Z 5.5 and plans again from
the measured position. Only a completed passage advances the replacement
corridor. The body changes horizontal velocity by at most acceleration ×
0.02 per tick. The application caps the trial at 400 ticks and ends on
first gate contact. Each forward forecast uses one moving capsule sweep.
A retreat here has a clear floor behind the body and no second obstacle.

| Speed | Acceleration | Horizon ms | Interval ms | Predicted stop distance | Outcome |
|---:|---:|---:|---:|---:|---|
| 2 | 5 | 600 | 20 | 0.38 | Recovered in 221 ticks |
| 2 | 5 | 600 | 100 | 0.38 | Recovered in 223 ticks |
| 2 | 5 | 600 | 300 | 0.38 | Recovered in 235 ticks |
| 2 | 5 | 600 | 700 | 0.38 | Contact at tick 48 |
| 2 | 5 | 200 | 20 | 0.38 | Contact at tick 48 |
| 2 | 2 | 600 | 20 | 0.98 | Contact at tick 49 |
| 2 | 4 | 600 | 20 | 0.48 | Recovered in 233 ticks |
| 2 | 8 | 600 | 20 | 0.2304 | Recovered in 213 ticks |
| 1.5 | 5 | 600 | 20 | 0.21 | Recovered in 249 ticks |

Tick counts include the first step. The default cancellation control stopped
at X 14.18 after 40 ticks without a replacement or acknowledgement. A faster
2.5-unit/s control happened to pass before the gate arrived. These outcomes
depend on the relative timing. The forecasts use a constant cruise velocity
and cannot anticipate a later change in gate motion. The stopping distance
starts when braking is commanded. It excludes time spent awaiting an update.
Only uninterrupted stops are compared to the predicted distance.

Linux native and Chromium matched all 17 reported values within 0.001
across 11 cases with five exact repeats on each backend. Uninterrupted
stopping distances matched within 0.001. For the first row the median
whole trial took 16.0 ms native and 22.7 ms Chromium. The harness also
replayed the last recovered entry pose in seven batches of 512 plan,
passage, follow and retire cycles. Median throughput was 143,335 cycles/s
native and 49,709 Chromium. Each batch holds one live corridor at a time.
Native includes baking one mesh per batch. Chromium reuses an adopted mesh.
The batch excludes physics and repeats the same short request, so it
measures the recovery query path in isolation from the moving-gate trial.

## Obstructed retreat

Run `python3 examples/lockgate/retreat.py` after the Lockgate build.
A second kinematic box moves from Z 3 to Z 5 at X 13.58 while the dynamic
capsule brakes for the front gate. At tick 40 the capsule stops at X 14.18,
its corridor retired. The front gate continues along Z at 4 units/s, clear
of the retreat footprint in X. The rear box stops in the direct return path.
Optional side panels close either side. The floor, gravity and 20 ms ticks
with four Rapier substeps remain active.

The application passes up to eight ordered lateral offsets and a budget of
up to 24 capsule casts. Zero requests a straight retreat. Any other offset
requests a lateral move, a reverse move to X 13 and a lateral return to
Z 5. Each leg takes 60 ticks with bounded acceleration from rest to rest.
Each cast covers an entire segment against the stationary rear box and
panels. This works because motion along each axis is monotone and those
obstacles remain stationary through the forecast. Moving or rotating them
during a leg would require new predictions and collision checks.

| Result | Meaning |
|---|---|
| 1 Selected | The first fully tested clear option in caller order |
| 2 UnableToRecover | Every submitted option had a confirmed obstruction |
| 3 InsufficientForecast | No clear option found and at least one trajectory extended beyond known poses |
| 4 BudgetExhausted | Too few remaining casts to check the next complete trajectory |

Backend errors fail the call separately. The last three outcomes leave the
body stopped and the passage unacknowledged. They make no global claim
about unsubmitted routes. Only an explicit test override drives a rejected
straight retreat. A successful return retracts the panels, releases the rear
box and waits 60 ticks before requesting a fresh journey. The body crosses
in 202 more ticks. No step resets its pose.

The Linux replay matched Chromium within 0.001 for all 14 measurements in
11 cases with five exact repeats per backend. Four detours needed 3–6 casts
and finished without obstacle contact in 482 ticks including braking. Six
other cases stayed stopped at tick 40, two per non-success outcome. The
forced straight retreat hit the rear box at tick 59. Median whole-run times
across successful cases ranged from 21.45 to 37.41 ms native and 21.3 to
32.4 ms Chromium. Closing both sides rejected all three options in five
casts and took 4.69 ms native and 1.3 ms Chromium. Native includes mesh
baking and Chromium reuses the adopted mesh. Timings include physics and
therefore depend heavily on how long the trial runs.

## Changed motion during retreat

Run `python3 examples/lockgate/divert.py` after the Lockgate build.
The rear box now breaks its stationary forecast. After the first 60-tick
side step it waits five ticks into the reverse leg, then moves from Z 5
to Z 4 at 2.5 units/s. The controller samples velocity on its own cadence.
Each sample before braking casts a capsule at the reverse speed cap against
the observed linear translation. On a hit, the app computes a discrete
braking distance and checks the proposed stopped capsule against the
remaining rear rail to its known endpoint.

The caller supplies observation interval, horizon, braking limit, retry
permission and a test-only observation switch. The controller can brake
and hold, then check one alternate consisting of two 60-tick legs from
the measured stop. It waits for the rear actor to settle before casting
those two segments. A successful return leads to a new journey. The
original corridor stays cancelled. No movement resets the capsule pose.

Read element 14 of the result independently of the original plan in
element 0. Element 9 records actual contact. Element 15 counts extra
sweeps after the four initial casts.

| Code | Outcome |
|---|---|
| 1 | Recovered via the alternate after braking |
| 2 | NoSafeAction within the tested brake, hold and retry options |
| 3 | Caller declined retry after stopping |
| 4 | Contact before the controller could invalidate the retreat |

NoSafeAction hands control back immediately, potentially with nonzero
velocity. It cannot guarantee continued safety. Only the observation
control keeps stepping under braking after the projected stop conflicts
with the rail. An unexpected change after the retry checks would require
further revalidation. The fixture bounds the changed reverse leg and
recovery to 240 ticks, with at most one scheduled sweep per tick, one
stopping check and two retry casts.

With a 400 ms horizon and a braking limit of 5 units/s² these were the
measured outcomes. Counts start from the beginning of the crossing.

| Observation interval | Outcome | Tick | Extra sweeps |
|---|---|---:|---:|
| None | Contact | 119 | 0 |
| 20 ms | Recovered | 507 | 9 |
| 100 ms | Recovered | 507 | 5 |
| 200 ms | Recovered | 512 | 5 |
| 280 ms | Recovered | 510 | 5 |
| 300 ms | NoSafeAction | 115 | 3 |
| 400 ms | Contact | 119 | 1 |

Continuing the 300 ms case under braking produced contact at tick 121.
At 200 ms, reducing the limit to 1 unit/s² changed the predicted braking
distance from 0.0367 to 0.2083 and yielded NoSafeAction. At 20 ms cadence
and the higher braking limit, cutting forecast length to 40 ms also left
insufficient room. All three observation controls confirmed contact.
These thresholds depend on the starting phase, speed and geometry.

Across 15 cases, 22 measurements repeated exactly five times per backend
and agreed within 0.001 across Linux native and Chromium. Median wall time
for a complete 20 ms cadence trial with the original 400 ms forecast and
braking limit 5 was 13.66 ms native and 21.2 ms Chromium, including scene
setup and physics. Native bakes a mesh and the browser reuses one.

## Geometry windows

After building Lockgate, run `python3 examples/lockgate/chunks.py` with
Playwright and Chromium. It generates eight adjacent four-metre strips,
each containing a floor at y = 0 and a ramp at y = 5 + x/8. The two
levels have different area and flag pairs. It also generates an alternate
third strip raised two metres and an independent all-eight BSN2 oracle.
See [the chunk format](../../packages/nav/README.md#independently-delivered-geometry).

The application reads in parallel with asyncio or fetch and supplies the
complete desired selection to Blood in ID order. It deliberately holds a
superseded result until a later request, rejecting it under both cancelled
and newer generations. Old revisions and damage to the final byte also
leave the output sentinel and both live routes intact. Cancellation here
discards results and does not abort transport. The application serializes
the bake and swap, closes the previous handle and checks for a stale query.

* With only strips 1 and 2, neither destination at x = 16 projects.
* With strips 1, 2, 4 and 5, both paths end partially at x = 7.5. Inserting
  the raised strip gives the same frontier. The allowed climb is 0.25 m.
* Filling the gap with the matching strip restores the two full-bake
  routes exactly, including upper corner heights of 5.3393 and 7.125 m.
  Every complete lower route drives the same dynamic Rapier capsule for
  350 steps with 349 ground contacts and zero wall or roof contacts.
  The application keeps its physical doorway and floor loaded throughout.
  The upper route tests navigation only. Physics assets never stream.

The window accepts five 220-byte files per request plus a single delayed
220-byte response. Allow for delivery buffers, 1,100 bytes of concatenated
input, 60 bytes of descriptors, 848 bytes of output and any copies during
baking. At most two test meshes coexist during publication. This excludes
the host's independent demo mesh, renderer, physics and backend storage.
Blood, Rapier and Recast WASM capacities were 1,179,648, 1,245,184 and
67,108,864 bytes respectively at the first join, last join and final full
bake. These are linear memory capacities, not live allocation counts.

Median milliseconds over 12 swaps of each kind in one Linux run with
Blood 0.0.25 and Chromium 156. Timings include assembly where applicable,
bake, swap, retirement and a stale query. They exclude file delivery,
physical simulation and the subsequent path comparison.

| Selection | Native | Chromium |
| --- | ---: | ---: |
| Four strips with gap | 1.83 | 3.85 |
| Five connected strips | 2.30 | 4.85 |
| Full eight-strip recipe | 3.53 | 6.20 |

## Height edits at chunk boundaries

Run `python3 examples/lockgate/seams.py` after building. This uses the
eight stacked strips above with a 16-column fixed grid. Both hosts
assemble eight BSC1 packets in Blood, replacing one packet per variant,
and check each output against an independently generated recipe.

A one-metre step across strip three interrupts only the edited floor.
Moving the step to the upper floor opens the lower route. Editing the
sixth strip beyond the destination preserves both routes. Each edit
rasterizes six columns, including both adjoining strips, and reuses ten.
The hosts compare every successful update with a fresh bake on both
floors and with one another. The lower capsule crosses only on complete
routes. Its floor and doorway stay resident. This tests navigation-driven
admission and physical crossing, without changing collision geometry.

The replay rejects a shifted horizontal seam, changed vertical bounds,
a missing strip, a five-column budget and an update using a retired key.
Failed attempts leave the previous paths queryable. Reapplying the
original recipe consumes zero rasterizations. The test uses 1,760 bytes
of packet input and a 1,328-byte output per assembly. The browser cache
reports at most 15,120 bytes of recipe and pristine tile data in this
run. This excludes live Detour meshes, scratch allocations and test
oracles. The replay stores its variants in advance.

Across 50 height edits on Linux, median update versus full bake took
1.44 versus 3.49 ms natively and 3.35 versus 7.10 ms on Chromium 156. Both timings
include mesh construction. Updates include retirement of the live mesh.
Assembly, path checks, oracle destruction and physics are outside the
timed intervals. See [the API limits](../../packages/nav/README.md#replacing-heights-across-seams).

## Transferring routes on two decks

After the build, run `python3 examples/lockgate/terrain.py`. Two groups
on each deck move across the stacked strips. Each group has 50 Rapier
balls. The application schedules a one-metre step on one deck after
planning, before movement. It compares a new bake and all 200 fresh plans
with a six-column update and optional corridor claims.

| Result per edit | Bodies |
| --- | ---: |
| Unchanged distant columns, transferred once | 100 |
| Other deck within updated columns, replanned successfully | 50 |
| Interrupted deck, no complete route, held in place | 50 |

The test changes each deck separately. It requires the old routes to be
closed and rejects duplicate and skipped-generation claims. A weighted
plan and a journey on the distant deck require replanning as well. A
separate off-mesh input must fail without disturbing pending routes.

The replay compares both XYZ funnel points and final XYZ positions for
every body against the full rebuild. Missing routes have zeroed points.
The application drives each moving body to the projected endpoint over
50 zero-gravity steps with two substeps each. The balls move in separated
lanes. This checks physical integration of the chosen velocities. The decks
are navigation geometry only. This fixture measures neither crowd
avoidance nor supported movement on a ramp.

Across eight timed runs per mode after warmup, median full versus selective
times were 21.64 versus 23.04 ms on Linux and 40.80 versus 34.65 ms in Chromium 156. Each run
includes initial mesh construction, planning, replacement, stale handle
checks, path inspection and physical stepping. Browser module loading
and result transfer are outside the interval. Mode order alternates.
These totals do not isolate the cost of a claim or guarantee a speedup.

## Separating route costs from physics

After the Lockgate build, run `python3 examples/lockgate/transfer.py`.
For a paired comparison with the previous browser host, run from a
checkout with the #475 merge in its history.

```sh
git show 748703a6a7734f302a1d17924bca1aec89d92b0b:backends/nav-web/host.mjs > target/previous-host.mjs
python3 examples/lockgate/transfer.py --previous-host target/previous-host.mjs
```

Only pass trusted JavaScript. The comparison loads the supplied module in
a separate local Chromium page. Both pages run the current Blood WASM
application with identical recipes. The measured interval covers adopting
the new mesh, checking candidates and retiring the old generation. It
excludes Recast rasterization and browser setup.

The browser host now remembers at most one verified outgoing edge for each
ground polygon during one synchronous publication. An alternate next
reference requires a new portal check. Filters and the funnel between
the actual endpoints are checked per route. No verification record lives
past that swap. A successful claim preserves validity of the projected
route. Replan for a new preference or an optimality requirement.

### Paired measurements

The app alternates the mode order across eight repetitions on each deck
after warmup. Every mode must reproduce the fresh bake's route points and
final body poses. Mode 0 rebuilds 16 columns and replans all routes.
Mode 1 patches six columns and replans all routes. Mode 2 patches six,
attempts 200 claims and replans the 100 misses. The app also checks old
handle retirement and two ineligible probes. All times below are median
milliseconds across 16 runs per mode in one Linux and Chromium 156 trial.

| Host and mode | Update | Claim | Replan | Inspect funnel | All navigation | Physics |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Linux 0 | 4.397 | — | 0.394 | 0.054 | 4.926 | 12.595 |
| Linux 1 | 1.742 | — | 0.334 | 0.048 | 2.354 | 11.910 |
| Linux 2 | 2.107 | 0.012 | 0.188 | 0.047 | 2.437 | 12.380 |
| Chromium 0 | 6.45 | — | 1.60 | 0.60 | 8.90 | 14.25 |
| Chromium 1 | 3.20 | — | 1.90 | 0.50 | 5.60 | 15.50 |
| Chromium 2 | 3.45 | below resolution | 0.80 | 0.55 | 5.00 | 13.80 |

Update includes candidate verification for mode 2. Navigation includes the
stale-handle probes. Each column is summarized independently. Physics
includes velocity assignment, 50 solver steps with two substeps per step
and pose reads. These intervals exclude initial creation and planning.
The native clock uses monotonic microseconds. Browser timings use
`performance.now()`, so a short batch can fall below clock resolution.
An estimate of verification overhead subtracts paired mode 1 publication
from mode 2 in Chromium. Native uses the entire paired update difference,
which also includes rasterization noise. Either estimate can be negative.

The estimated verification cost was 0.37 ms native and 0.70 ms in
Chromium. Relative to patching with full replanning, the paired navigation
difference for selective transfer was +0.25 ms native (faster in 7 of 16)
and −0.30 ms in Chromium (faster in 11 of 16). On these short routes,
selective transfer did not consistently save time.

Against the #475 host, median Chromium publication time fell from 2.00 to
0.95 ms over 24 alternating pairs after warmup. The paired median difference
was −0.95 ms. The new host was faster in 21 pairs. Both produced identical
route and body traces. These timings depend on path overlap and host load.

### Converging on one exit

Fifty distant lower-deck bodies aim for the same 0.1 m exit radius at
4 m/s. The application removes arrivals. The other bodies follow the
separated-lane schedule above or hold when blocked. The test checks both
decks and all three update modes against the same fresh-bake oracle.
It samples Rapier contact state after each 20 ms step, counting unordered
pairs among the fifty once per step. A continuing contact counts again
on the next step. Contacts wholly between samples can be missed.

| Caller release policy | Arrivals | Worst release wait | Longest travel after release | Last arrival | Pair-contact samples |
| --- | ---: | ---: | ---: | ---: | ---: |
| All together | 50 | 0 s | 3.12 s | 3.12 s | 5,897 |
| One every two steps | 50 | 1.96 s | 3.08 s | 5.04 s | 0 |

Both hosts agreed in these runs. Metering trades later release and total
completion for fewer contacts here. No scheduling rule is built into
navigation. The shared-case physics interval includes the application's
steering, proximity checks, contact sampling and removal.

## Route length, overlap and edit location

After the Lockgate build, run `python3 examples/lockgate/coverage.py`.
Use `--pairs 1` for a smoke test. The default is eight alternating pairs
per case. The same command runs after the [installed kit build](#running-with-the-source-kit).
The example takes about a minute or more depending on the machine.

The application supplies 200 pairs of X coordinates on two 128 × 8 m
decks, with 32 strips and 64 tile columns. Before editing, it reads the
actual polygon count of every Detour corridor. After a one-metre step
appears on the lower deck, both strategies patch six columns. One plans
all routes again. The other verifies and claims eligible routes and
replans every miss. Both must match an independent full bake for all
projected endpoints, held bodies, final poses and contact counts. Every
claim must agree with the expected affected columns on these straight
routes. No new policy is installed in the SDK.

For common routes, the groups occupy the same X interval with a small
offset between same-deck groups. Spread routes start in different columns.
X seams count distinct requested crossings by floor, row and boundary
over all such crossings. This measures spatial overlap, not actual cache
hits. The mixed case sends half the bodies through the edit. Early and
late place the edit near the start and end of the same long routes.
Each of those edits invalidates every corridor, even on the unchanged
floor. A failed claim requires a fresh search, which can still succeed.

### Navigation cost on 200 routes

Each cell in the last two columns gives the median paired time difference
in milliseconds for selective transfer minus replanning, then how often
transfer was faster out of eight pairs. Negative values favor transfer.
Timing includes the height patch, candidate verification, handle checks,
claims, remaining searches and funnel reads. It excludes initial loading,
planning, diagnostic polygon counts and physics. The runner prints both
absolute medians, paired ranges and the separate physics interval.

| X span and layout | Median polygons | X seams | Kept | Linux | Chromium 156 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4 m common | 3 | 4/200 | 200 | +0.432 (2/8) | -0.799 (5/8) |
| 4 m spread | 3 | 108/200 | 200 | +0.207 (1/8) | -0.451 (5/8) |
| 12 m common | 7 | 12/600 | 200 | +0.555 (3/8) | -1.150 (8/8) |
| 12 m spread | 7 | 108/600 | 200 | -0.111 (4/8) | +2.099 (2/8) |
| 52 m common | 27 | 52/2600 | 200 | -0.128 (7/8) | -1.349 (6/8) |
| 52 m spread | 27 | 108/2600 | 200 | -0.627 (7/8) | -0.300 (6/8) |
| 108 m common | 54 | 108/5400 | 200 | -0.774 (8/8) | +0.050 (4/8) |
| 52 m mixed | 27 | 104/2600 | 100 | -0.227 (6/8) | -0.300 (5/8) |
| 108 m early | 55 | 108/5400 | 0 | +0.469 (4/8) | +0.500 (2/8) |
| 108 m late | 55 | 108/5400 | 0 | +0.341 (3/8) | -0.400 (5/8) |

**Choose from measurements on the target host.** On native, both 52 m
layouts favored transfer in seven pairs, while both 4 m layouts favored
replanning in at least six. In Chromium the 12 m common and spread cases
had opposite results despite identical lengths and claim counts. Try
selective transfer first for many reusable long corridors. Measure both
paths on a representative edit trace before committing to a strategy.
When all routes cross dirty columns, no claim can save a search. Use an
ordinary patch and replan if the application already knows this. Small
timing differences here are noisy. In particular, a single 4 m common
Chromium pair took 45 ms longer with transfer. These trials do not
support a universal length threshold or an automatic selector.

### A physical doorway after planning

The same 50-body exit group starts 8 or 12 metres from its destination.
Two optional fixed Rapier boxes leave a 0.32 m opening half a metre
before the goal. They are added after navigation planning and do not
modify the navmesh. Every run transferred 100 of 200 corridors in
selective mode, replanned 50 successfully and held the other 50.
All 50 exit bodies arrived. Both hosts agreed on the samples below.

| Approach | Opening | Release | Last arrival | Worst travel | Body pairs | Post contacts |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 12 m | Open | Together | 3.12 s | 3.12 s | 5,891 | 0 |
| 12 m | Open | Metered | 5.04 s | 3.08 s | 0 | 0 |
| 12 m | Narrow | Together | 3.24 s | 3.24 s | 5,778 | 50 |
| 12 m | Narrow | Metered | 5.04 s | 3.08 s | 0 | 6 |
| 8 m | Open | Together | 2.16 s | 2.16 s | 3,852 | 0 |
| 8 m | Open | Metered | 4.08 s | 2.12 s | 0 | 0 |
| 8 m | Narrow | Together | 2.30 s | 2.30 s | 3,741 | 72 |
| 8 m | Narrow | Metered | 4.18 s | 2.26 s | 94 | 45 |

Release together has zero admission wait. Metering waits up to 1.96 s.
Travel starts at release. Contacts are sampled per pair after each 20 ms
step, including persistent contact on successive steps. The balls move
under zero gravity. A valid ground corridor alone does not establish
physical clearance through a newly introduced obstacle. These results
also do not establish route optimality. Replan when the application
requires the best current path or changes its preferences.

## Ground support on changing ramps

After building, run `python3 examples/lockgate/grade.py`. The same
command works in the [installed source kit](#running-with-the-source-kit)
with this example copied in. The test compares 22 native and Chromium
runs, including the full per-step trace within 0.001. No SDK movement
policy or global world is required.

The application plans a direct Detour corridor from x = 2 to 18 m at
z = 4 m. Three Rapier triangle meshes follow the same initial profile as
the BSN2 recipe. An upright, rotation-locked dynamic capsule has radius
0.2 m and half-segment 0.5 m. The caller provides grade (rise/run),
requested speed, drive acceleration, lookahead and the obstruction schedule.
The nonzero drive cases step at 20 ms with two substeps under gravity
of 9.81 m/s². The frictionless materials isolate the application drive.

* The application advances the corridor from the measured foot pose on
  every tick. It checks the route handle after stepping. Neither dropping
  the centre panel nor moving the gate edits the navigation mesh.
* `World.pair` and `World.contacts` supply the previous step's support.
  The sample accepts a floor-to-capsule normal with Y above 0.85 and
  separation at most 1 cm. It steers toward the funnel target in X and Z,
  projects the velocity change onto the contact plane and bounds the
  change with `bloodsport.nav.SpeedLimits.advance`. Without support the
  caller applies no drive. The drive acceleration limits the requested
  change, excluding solver impulses and gravity. It is not a tire model.
* A positive lookahead enables a horizontal capsule sweep against the
  gate and a downward floor ray at one point ahead. A gate hit or missing
  floor requests a stop. The checks are discrete. They can miss a narrow
  gap or a late obstruction. The application supplies a stopping speed
  estimate with a 3 m/s² gravity reserve for this range of slopes.
* The gate slides across the route during ticks 30–79 and withdraws
  during ticks 210–259. In separate runs the 4 m centre panel disappears
  at tick 30 and returns at tick 210. A permanent removal tests timeout.
  Arrival under gravity needs support, less than 4 cm longitudinal and
  10 cm lateral error and longitudinal speed below 0.25 m/s. A fall is
  recorded once the capsule centre is 0.5 m below the reference ramp.

### Measured outcomes

At 3 m/s the flat zero-gravity control prescribed velocity directly and
arrived after 267 steps without ground contact. The supported flat run
used a 10 m/s² drive and arrived after 292 steps with 274 supported.
Steering only along X on that flat mesh reached x = 18 but drifted 0.75 m
sideways and timed out at 600 steps. The full controller corrected this
drift. The table uses the same 3 m/s request and 10 m/s² drive.

| Grade | Clear arrival, supported / steps | Gate contacts without probe | Gate arrival with 1.5 m probe | Fall without floor probe | Panel restored, arrival with 1.5 m probe |
| --- | ---: | ---: | ---: | ---: | ---: |
| +12.5% | 283 / 297 | 96 | 8.46 s | 2.74 s | 8.46 s |
| +25% | 293 / 308 | 91 | 8.64 s | 2.82 s | 8.64 s |
| −25% | 278 / 289 | 98 | 8.18 s | 2.72 s | 8.20 s |

Gate contacts count sampled steps. All three gate runs with 1.5 m of
lookahead had zero sampled gate contacts. The permanent gap left the
capsule at x = 6.78 m at timeout. With only 0.3 m of lookahead on the
descent, one run registered 97 gate contacts and another fell into the
gap despite requesting a stop. With the drive reduced to 1 m/s² on the
+25% ramp, the capsule slid backwards off the start. The Detour handle
remained queryable even during falls. Route validity alone cannot establish
support, braking distance or continuous collision clearance.

### Permanent slope changes

After the same build run `python3 examples/lockgate/publication.py`.
It compares 16 Linux and Chromium trials using the same dynamic capsule,
gravity and contact controller. Each trial requests one edit. Following
the [region publication example](../physics/regions/README.md), Lockgate
keeps the occupied approach and stages a separate Detour mesh. It plans
from the measured foot position to the revised goal and checks the endpoint
height before committing. The native app restores the candidate from BSN2
at the edit. Chromium prepares both meshes in advance and releases any
unused mesh after the trial.

At step 30 the capsule is still on the approach. Between solver steps,
`World.publish_instances` replaces the two downstream bodies in one batch
with two six-metre instances of a shared triangle mesh. The seam moves
from x = 12 to x = 14. The app checks that both old bodies and colliders
are dead and the old corridor reports closed before steering again.
Rays at x = 10 and 16 must hit the expected panel handles and surface
heights within 1 mm. The Detour endpoint uses a separate 0.30 m tolerance
for voxelization. Rapier supplies support. The capsule is never repositioned.

| Initial → new grade beyond x = 8 | Supported steps / arrival step | Final capsule centre Y (m) |
| --- | ---: | ---: |
| +12.5% → +25% | 289 / 304 | 4.196 |
| +12.5% → −12.5% | 272 / 293 | 0.455 |
| −12.5% → +12.5% | 284 / 294 | 0.946 |
| −12.5% → −25% | 269 / 287 | −2.788 |

For each row, three other runs supplied a duplicate replacement handle,
omitted the middle navigation panel, or delayed the edit until step 140.
The app declines the late request because the capsule already occupies the
changed region. All 12 rejections kept both original colliders and matched
the unedited native motion trace exactly (283 supported steps, 297 uphill
or 289 downhill to arrival). All 16 cross-host traces matched exactly in
this run. The test permits differences below 0.001 in each trace field.

This policy assumes one writer and no intervening readers. A failed check
after physics accepts the batch ends the trial. There is no cross-system
rollback. The occupancy test uses one capsule moving forward on this strip.
The example assumes matching authored inputs and does not validate arbitrary
geometry, evacuate occupied panels or establish continuous support.

### Repeated edits with occupied panels

Run `python3 examples/lockgate/shuttle.py` after building Lockgate. One
simulation thread owns three dynamic capsules, their corridors and all
panels for up to 2,400 steps of 20 ms. Each capsule follows a straight
lane at a nominal 3, 2.5 or 2 m/s with the same support, traction and
gravity controller as the single-capsule example. The three bodies remain
in the same world throughout the run.

At each group arrival the app requests one grade change and retargets all
three corridors back toward x = 3. At each poll it defers while any capsule
extends to x = 8 or beyond. This conservative test covers all three upright
capsules on this strip. The first vacant poll deliberately submits a duplicate
replacement handle. Both old colliders and the return routes must stay
usable. The app retries with a separate candidate at the next poll. It
stages a new outbound corridor for every measured pose before publishing
either change (+12.5% to +25%, then −12.5%). Each successful swap checks
all three retired corridors for closure before the next movement command.

The caller sets the poll cadence, request lifetime and corner lookahead.
Expiry wins over a simultaneous poll and ends the trial without publishing.
Chromium stages four distinct meshes up front, including a disposable one
for the failed batch. Linux builds each candidate on demand. The driver
checks remaining browser mesh handles at teardown. Exclusive ownership
must span the whole swap. A post-commit invariant failure stops simulation
without cross-system rollback.

| Poll interval in steps | First edit wait including retry | Second edit wait | Final arrival step | Supported samples per capsule |
| ---: | ---: | ---: | ---: | --- |
| 1 | 261 | 263 | 1,552 | 1,500 / 1,509 / 1,529 |
| 10 | 270 | 270 | 1,584 | 1,530 / 1,542 / 1,561 |
| 50 | 350 | 300 | 1,800 | 1,747 / 1,747 / 1,773 |

Waits are simulated steps. Samples include the initial pose. All three
runs observed one, two and three occupants during deferral. The separate
lanes produced zero sampled capsule pair contacts. These runs measure
occupancy and floor support, with no crowd avoidance challenge.

On this unobstructed strip, a 0.75 m lookahead keeps the longitudinal
drive aimed at the destination when an intermediate corner is near or
behind the capsule. This shortcut assumes clear straight lanes and would
be unsafe around obstacles. With lookahead disabled, one capsule settled
near x = 8 and the request expired after 800 steps. A 100-step deadline
expired with all three still on the ramp. A 270-step deadline at cadence
10 expired exactly when a rejected batch was due for retry. Native and
Chromium matched on every trace field in all six cases (test tolerance
below 0.001). The test checks support at arrival and counts contact
samples, without assuming continuous support.

### Turning between walls under gravity

Run `python3 examples/lockgate/slalom.py` after the Lockgate build.
The same dynamic upright capsule now weaves above, below and above
three alternating wall footprints in XZ. Recast omits the blocked strips
and erodes walkable space by two 0.25 m cells. Rapier has three actual
fixed boxes. The capsule starts at (2, 4) in XZ and aims for (18, 4).
Arrival requires support, less than 6 cm of XZ error and less than
0.25 m/s horizontal speed.

The caller selects the corner acceptance radius, approach speed, drive
acceleration and number of extra plans. The app records up to 32 Detour
corners per plan. It advances the cursor only within the selected XZ radius,
aims at that corner and caps speed using remaining distance. It requests
zero speed at the final corner. Contact normals constrain the change in
velocity to the support plane. The app caps yaw commands at 5 rad/s and
reads back the body's rotated +X axis. It issues no new drive or turn
command without support.

* Budget 0 keeps the +12.5% terrain throughout. Budget 1 reserves one
  plan for a change beyond x = 8 after the capsule reaches x = 6.25.
  This uses the same exclusive two-panel publication and retirement
  checks as above. The new path starts at the measured foot position.
* Budget 2 also allows one retarget when the XZ distance between the body
  and its live Detour projection exceeds 0.40 m. The app then limits the
  acceptance radius to 0.25 m and approach speed to 1 m/s. In this run
  it retargeted at step 66 and published the new slope at step 139.
  The trigger sample retains the pre-retarget projection. A failed plan
  stops the trial. The budget counts plans, without a wall-clock deadline.

The table reports pre-step samples including the initial pose. Path error
is maximum XZ distance to the closest segment of the active corner snapshot.
Projection error measures distance to the live corridor position returned
by following the body each step. Heading error compares facing with actual
XZ velocity at speeds of at least 0.5 m/s. Both movement and orientation
come from Rapier. The 20 ms step uses two substeps.

| Grade after edit | Radius m / approach m/s / drive m/s² | Plans after initial | Arrival step | Supported / wall contacts | Max path / projection error m | Mean / peak heading error ° |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Unchanged | 0.25 / 1 / 10 | 0 | 377 | 367 / 0 | 0.058 / 0.319 | 1.1 / 18.7 |
| −12.5% | 0.25 / 1 / 10 | 1 | 371 | 353 / 0 | 0.072 / 0.319 | 1.2 / 18.7 |
| +25% | 0.25 / 1 / 10 | 1 | 379 | 366 / 0 | 0.060 / 0.319 | 1.3 / 18.7 |
| −12.5% | 0.25 / 1 / 4 | 1 | 634 | 632 / 0 | 0.102 / 0.196 | 2.0 / 17.2 |
| −12.5% | 0.25 / 3 / 10 | 1 | 360 | 344 / 0 | 0.121 / 0.078 | 1.7 / 18.7 |
| −12.5% | 1.5 / 3 / 10 | 1 | 336 | 319 / 23 | 0.559 / 9.453 | 5.2 / 45.0 |
| −12.5% | 1.5 / 3 / 10 | 2 | 415 | 393 / 0 | 0.379 / 0.537 | 4.3 / 75.5 |

The aggressive one-plan run reached the goal despite wall contacts and a
large projection lag. Recovery reduced both at the cost of a larger peak
heading error and 79 more steps. A zero-radius, zero-approach control stayed
at the first corner until the 1,000-step limit. Linux and Chromium matched
on all eight traces and path snapshots (test tolerance below 0.001).
This example measures one capsule on an authored course. Contact counts
sample solver pairs. They cannot establish continuous clearance or crowd
avoidance.

## Physical crossing benchmark

Build once as above, then run `python3 examples/lockgate/bridge.py`.
This independent consumer drives the same Rapier, navigation and
Blood bindings on Linux and in Chromium. It does not start audio.
Each trial creates and closes its own world, mesh and corridors. The
example owns all admission, routing, queueing and removal decisions.

The caller supplies population, solver substeps, avoidance blend and the
interval between waves of four bodies. Each step is 40 ms. A gate blocks
the approach for the first 145 steps. Approaching bodies steer around
the wall. Once beyond the gate the closest applicant to the link entrance
takes the next turn, with lower slot breaking ties. Others aim for a
staging line at X 12.5. The ticket passes on entry, allowing several
bodies to cross in single file. The order can favor a recent arrival.

The app preserves vertical velocity under gravity. It suspends ground
following at the departure point and drives across the physical box over
the channel. Acknowledgement of link 71 requires both a recorded Rapier
contact with the span and observed arrival near its far endpoint. Ground
following and avoidance then resume. Only passing X 21.5 on the far bank
counts as an arrival. Completion of the bounded run need not mean every
agent arrived. Check the counters. The fixtures below require full arrival.

The optional [neighbor index](../../packages/nav/README.md) replaces the
full scan in both benchmarks. We assign slots in spawn order and rebuild
the position snapshot each step. Squared XZ distance and slot order
determine the closest twelve neighbors within 1.2 m. A truncated query
with its twelfth neighbor closer than 0.4 m fails the trial to avoid
silently omitting a possible contact. Minimum separation uses 3D center
distance. Counts of tested and exhaustive directed pairs compare distance
checks only, excluding index build, hash collisions and ordering costs.

One Linux x86-64 / Chromium 156 run used eight substeps and a 0.45
steering blend. Each wave had at most four bodies. Times are totals
inside the export, including native mesh setup. Browser modules and mesh
were loaded before timing. Every trial recorded one acknowledgement and
a far-bank arrival per admitted body.

| Bodies | Wave interval in steps | Peak active | Last arrival step | Minimum spacing (m) | Elapsed time (ms) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 32 | 16 | 396 / 396 | 0.288 / 0.288 | 82 / 463 |
| 50 | 32 | 35 | 754 / 754 | 0.288 / 0.288 | 240 / 534 |
| 50 | 20 | 50 | 769 / 771 | 0.286 / 0.286 | 367 / 737 |
| 200 | 32 | 46 | 2,229 / 2,229 | 0.287 / 0.287 | 1,319 / 2,609 |
| 200 | 4 | 200 | 2,097 / 2,072 | 0.284 / 0.284 | 3,866 / 6,740 |

In the densest run up to 15 bodies were in link traversal at once.
The last arrival came at 83.88 / 82.88 simulation seconds. We observed
112,355 / 109,205 pair contact samples and 3,753 / 3,747 bridge supports.
The deepest sampled overlap was about 16 mm. The index tested 3,642,958
of 14,964,516 possible directed pairs on Linux and 3,541,998 of 14,668,900
in Chromium. This reduction in distance checks does not imply a proportional
speedup. Increasing admission frequency increased congestion. At 50 bodies
it delayed completion even though spawning finished earlier.

## Closing and replacing a crossing

Run `python3 examples/lockgate/access.py` after building. This separate
scenario admits four bodies every four steps, uses eight solver substeps
and keeps the same 0.45 steering blend. The admission rules below live in
the application. A step lasts 40 ms.

1. At X greater than 11 a body requests a turn and keeps its original
   timestamp until entry. Stage at X 12.1. Among applicants with X at
   least 12.02 and squared XZ distance to the departure at most 0.95,
   choose the smallest request step plus a penalty. Every fifth slot
   pays zero, others pay the caller's bonus (0–100 steps). Lower slot
   breaks ties. At 25 steps this gives a one-second priority advantage.
2. If nobody meets the staging criteria or a reservation expires after
   18 steps, try the nearest applicant. A previous version allowed an
   obstructed ticket holder to keep the entrance indefinitely. With
   200 bodies only two finished within 6,800 steps. These escape rules
   and physical eligibility mean the priority window applies to ranked
   decisions only. This example does not promise FIFO or a wait bound.
3. Step 200 closes **admission** and revokes the outstanding ticket.
   The bridge stays physically present. Bodies already traversing must
   contact it, acknowledge link 71 and clear the far bank as usual.
4. At step 340 require the old crossing to be empty. Retire its mesh,
   check a retained corridor reports a stale handle and switch to a
   fresh mesh with link 72 at the same endpoints. Replan every waiting
   body from its actual position and keep its request time. Before entry
   verify that the admission ticket matches the active link. Failure
   to drain or replan ends the run, with no teleport or forced arrival.

The browser prepares the replacement recipe before timing. Native builds
it at the switch. Tests check each group finishes, actual priority decisions
differ from age-only choices, and no admissions slip through the closure.
Every request in these finite runs reached the far exit. Below, each pair
shows Linux / Chromium 156.

| Bodies | Bonus in steps | Replanned | First new entry | Max wait in steps | Last arrival |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 50 | 0 | 45 / 45 | 348 / 348 | 1,215 / 1,199 | 1,450 / 1,434 |
| 50 | 25 | 47 / 47 | 347 / 348 | 1,231 / 1,228 | 1,466 / 1,463 |
| 200 | 25 | 195 / 196 | 352 / 341 | 2,847 / 3,019 | 3,085 / 3,255 |

In the 200-body run all 40 priority and 160 ordinary requests crossed.
Five / four bodies were in transit at closure. Reservations expired
49 / 58 times, and 16 / 16 ranked decisions differed from oldest-first.
Mean wait from request to departure was 43.53 / 47.98 seconds, including
the closure. Worst sampled overlap was about 18 mm. Test the policy with
your own agent sizes, routes, arrival rates and latency budgets.

### Comparing admission policies after reopening

The application export `lockgate_dispatch(key,replacement,count,bonus,mode,stats)`
takes the same 33-float output as `lockgate_recover`. Mode 0 keeps the
above policy. Mode 1 changes three settings at step 340. Stage at X 12.5,
rank candidates at X ≥ 12.4 within squared distance 0.4 of the departure
and expire reservations after ten steps. Both modes preserve lateral
positions while staging. A trial that drew waiting bodies toward the
center jammed with 200 bodies.

The paired runs in access.py keep the same arrival schedule, priority
bonus of 25 steps, gates, topology change, physics and steering. Tests
compare the closure and drain counters before comparing the policies.
The pairs below give Linux / Chromium results. Wait includes the closure
and ends on entry to the link. Contact samples can count the same pair
on successive steps.

| Bodies | Mode | Worst wait (s) | Mean wait (s) | Pair contacts | Min center distance (mm) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 50 | 0 | 49.24 / 49.12 | 20.25 / 20.16 | 25,346 / 25,344 | 284 / 285 |
| 50 | 1 | 47.20 / 46.64 | 18.38 / 18.16 | 23,185 / 23,141 | 284 / 285 |
| 200 | 0 | 113.88 / 120.76 | 43.53 / 47.98 | 312,446 / 350,216 | 282 / 282 |
| 200 | 1 | 104.68 / 101.44 | 37.90 / 35.36 | 278,085 / 260,699 | 281 / 282 |

All requests completed. With 200 bodies the shorter reservation raised
expirations to 152 / 134. Minimum native spacing fell by 1.4 mm. The test
requires fewer contacts and lower worst and mean waits, minimum sampled
spacing above 275 mm and at most 5 mm regression. The 300 mm bodies still
overlap at times. These are observations for two finite arrival schedules.

## Four-way junction

Run `python3 examples/lockgate/junction.py` after building. This separate
scenario uses the left bank, with no gate or bridge crossing. Two opposing
flows move around the central wall and meet two perpendicular flows in the
same space. The application chooses eight requests per wave, alternating
start offsets and diagonal destinations. A plan must succeed before a
dynamic Rapier ball enters the simulation. Arrival requires a measured
distance below 0.30 m from its destination. The application removes the
body there and releases all corridors at the end of the run.

The [optional route queue](../../packages/nav/README.md#optional-route-request-queue)
limits new searches to the caller's batch size. The script checks wait
against an independent FIFO calculation. Each active body still updates
one retained corridor per 40 ms tick and considers up to 12 neighbors
within 1.2 m. The blend interpolates from target velocity toward Detour's
suggestion. Rapier handles contacts with other balls and the fixed wall
using eight substeps and zero gravity. The test fails if the neighbor cap
could hide a pair closer than 0.4 m. Hash bucket scans and solver work
still depend on local density.

The export `lockgate_junction(key,count,interval,limit,blend,stats)` takes
8–200 requests, 6–20 ticks between waves, 1–8 new plans per tick, a blend
in [0,1] and 18 output floats in the order listed in junction.py. Native
uses key zero and builds a new mesh. The browser uses the adopted key.
The export returns false for invalid inputs or simulation errors. Check
the arrival count as well because the simulation stops after 1,000 ticks.

In a Linux x86-64 / Chromium 156 run, all bodies arrived. Each pair
below gives native / browser. Wait is maximum request-to-admission delay
in ticks. Last is the final arrival tick. Peak counts bodies inside the
four-meter square centered at X 10, Z 5. Contact samples can count an
ongoing contact on successive ticks.

| Bodies | Wave interval | Batch | Blend | Wait | Last | Peak | Pair samples | Min spacing mm |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 50 | 8 | 4 | 0.45 | 1 | 219 / 222 | 37 / 37 | 1,549 / 1,565 | 283 / 283 |
| 200 | 8 | 8 | 0 | 0 | 412 / 412 | 108 / 108 | 23,977 / 23,977 | 280 / 280 |
| 200 | 8 | 8 | 0.45 | 0 | 430 / 452 | 85 / 92 | 21,177 / 20,839 | 286 / 282 |
| 200 | 8 | 4 | 0.45 | 1 | 519 / 625 | 90 / 100 | 22,665 / 32,340 | 287 / 286 |
| 200 | 12 | 2 | 0.45 | 3 | 550 / 510 | 50 / 52 | 10,041 / 9,137 | 287 / 286 |
| 200 | 6 | 8 | 0.45 | 0 | 536 / 448 | 151 / 149 | 57,756 / 37,170 | 286 / 286 |
| 200 | 6 | 1 | 0.45 | 55 | 424 / 479 | 101 / 101 | 21,427 / 24,163 | 286 / 283 |

With eight requests every eight ticks and batch eight, adding avoidance
reduced perpendicular contact samples from 7,612 on both hosts to
6,059 / 5,799. The final arrival took longer. In the fastest arrival
schedule, serving one plan per tick added up to 2.2 s of waiting and
reduced pair samples but increased wall contacts. Both hosts reached
196 simultaneously active bodies with batch eight. Spacing is sampled
at tick boundaries among active bodies. The 300 mm balls can overlap.
Count limits bound new planning work, not wall-clock time or congestion.

### Changing destinations behind a closed exit

After the build run `python3 examples/lockgate/exits.py`. The export
`lockgate_exits(key,count,limit,stats)` uses the same junction loop with
eight requests every six ticks, a blend of 0.45, and a caller budget
of 2–8 searches per tick. Supply 31 floats in the order in exits.py.
Eastbound bodies aim for X 13.2. Westbound bodies enter from the outer
lanes so they can pass the ends of the gate.

The application owns the schedule and the destination of each body.

1. At tick 40 insert a fixed Rapier barrier across the east exit. Fail
   if any eastbound center advances past X 12.35 during the closure.
   The barrier occupies Z 2.5–7.5. The Detour ground mesh stays fixed.
2. At tick 195 queue every eastbound body for a destination change.
   First try a deliberately unreachable point in the canal. Check the
   retained path still ends at the original exit, then put the request
   at the back of the queue. Both attempts count against the budget.
3. On retry, send alternating eastbound slots toward alternate exits or
   holding positions. The simulation keeps following each old path
   until a successful change. Retarget from the latest solver position.
   A holding position cannot count as an arrival.
4. At tick 265 remove the barrier and queue the original east goal for
   every unfinished eastbound body. A pending change prevents retirement
   at an obsolete goal. Verify the endpoint after every successful update.
   Arrival still requires reaching the goal with a physical body.

The schedule deliberately includes time in contact with the gate before
rerouting. It demonstrates caller-directed recovery from a temporary
physical obstruction. A permanent change to walkable geometry needs a
mesh update and new handles, as in the crossing replacement example.

The test independently computes FIFO wait from the batch limit and
request count. Update wait runs from a change event to the successful
new plan, including failed attempts. Recovery runs from gate removal
to the first physical arrival at the reopened exit. Journey time runs
from initial request to arrival and includes all queueing and movement.
Times below are simulated seconds with 40 ms ticks, Linux / Chromium 156.

| Bodies | Budget | Mean update wait | Worst update wait | Recovery | Worst journey |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 50 | 2 | 0.258 / 0.258 | 0.48 | 0.52 / 0.52 | 11.28 / 11.28 |
| 50 | 4 | 0.124 / 0.120 | 0.24 | 0.48 / 0.52 | 11.52 / 11.36 |
| 50 | 8 | 0.053 / 0.053 | 0.12 | 0.48 / 0.48 | 11.40 / 11.24 |
| 200 | 2 | 0.983 / 0.987 | 1.96 | 0.64 / 0.60 | 13.24 / 14.84 |
| 200 | 4 | 0.483 / 0.488 | 0.96 | 0.48 / 0.48 | 15.80 / 13.72 |
| 200 | 8 | 0.233 / 0.234 | 0.48 | 0.44 / 0.52 | 13.72 / 12.64 |

All requests completed with empty queues. With 200 bodies and budget
eight, 10 / 11 reached alternate exits and 40 / 39 reached the reopened
exit. Gate contacts were sampled 205 / 230 times and body pairs
21,694 / 21,599 times. Minimum sampled spacing was 285 / 283 mm for
300 mm bodies. Faster plan service did not consistently reduce journey
time. These finite waves test FIFO servicing and completion, without
guaranteeing a wait bound under continued arrivals.

### Incremental updates during physical movement

Run `python3 examples/lockgate/works.py` after building. Use the exported
`lockgate_works(key,count,limit,mode,stats)` with 50–200 bodies, 4–8
searches per tick and 40 output floats for modes 1–2 or 42 for mode 3. Native takes
key zero. In the browser call `create({},true)` to load both blocker
recipes and create one persistent tile cache. Mode 1 changes only the
Rapier world. Mode 2 updates the mesh and replans every live route.
Mode 3 requests selective transfers before submitting the remaining routes.

At tick 30 add a fixed barrier extending the wall across the northern
passage from X 5–6, Z 0–3. At tick 195 remove it. All modes use waves of
eight every six ticks and skip ticks 30, 36 and 42 to separate the first
update from new admissions. The caller chooses this schedule and the
0.45 avoidance blend. The physical simulation keeps stepping at 40 ms.

On each topology change the application does the following.

1. Submit the new blocker set with zero rasterization budget. Require
   failure and inspect every live corridor on the current generation.
2. Retry with a one-tile budget. Native applies obstacles_bounded
   or obstacles_selective. The
   browser rebuilds from the cached recipe and replaces the host key.
   Both rerasterize exactly one tile. Check that every active old corridor
   now reports Closed. Even a route on a clean tile needs a fresh handle.
3. In mode 3 attempt one carry for each stale handle. The scenario keeps
   goals, filters and costs fixed. Verify each replacement is live. Queue
   only bodies without a replacement, in slot order. While waiting, command zero velocity
   and include the body in collisions and neighbor queries. Use the
   current Rapier pose at service time with 0.85 m projection tolerance.
   Admission still uses 0.5 m. No body is teleported to its projection.
4. For queued bodies compare the last pre-change waypoint to the first on the new route.
   A shift over 0.1 m counts as changed. This measures steering impact,
   including physical drift, and cannot prove polygon-level equivalence.

The northern probe from (3,1.5) to (9,1.5) had 2, 6 and 2 corners before,
during and after the change. A perpendicular control at X 10 stayed at
two corners. In the physical-only runs both probes stayed at two. These
diagnostic queries and handle checks are outside the agent search budget.
The benchmark checks the exact sum and maximum of FIFO waits, including
bodies that need a new handle but see almost no waypoint change.

One Linux x86-64 / Chromium 156 run gave the following results. Update
times in milliseconds cover the successful cached rebuild and generation
replacement. They exclude the deliberate failed attempt, probes and
subsequent replanning. These are individual samples, not deadlines.

| Bodies | Plans/tick | Close ms | Reopen ms | Stale handles | Changed waypoint | Longest pause, ticks |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 50 | 4 | 0.97 / 1.50 | 1.43 / 3.30 | 46 / 46 | 15 / 15 | 9 / 9 |
| 50 | 8 | 0.51 / 2.30 | 0.89 / 2.00 | 42 / 42 | 15 / 15 | 4 / 4 |
| 200 | 4 | 0.46 / 1.20 | 0.81 / 2.10 | 211 / 218 | 41 / 36 | 42 / 44 |
| 200 | 8 | 0.74 / 1.30 | 0.68 / 3.60 | 209 / 207 | 31 / 40 | 21 / 20 |

An agent can need a fresh handle twice. With 200 bodies and budget four,
170 / 182 replacement waypoints stayed within 0.1 m of their predecessors.
Horizontal flows waited a combined 1,917 / 2,039 body-ticks across 115 /
117 requests. Perpendicular flows waited 1,833 / 2,013 across 96 / 101.

All bodies finished. The next table compares the same physical barrier
and admissions with and without mesh updates. The contact columns count
body pairs sampled at tick boundaries. The updated runs recorded zero
contacts against the new barrier. Bodies still contacted one another and
the original wall. Minimum sampled center spacing in the updated runs
was approximately 0.283 m for 0.30 m balls.

| Bodies | Plans/tick | Last tick, physical only | Last tick, updated | Pair samples, physical only | Pair samples, updated |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 50 | 4 | 353 / 356 | 225 / 225 | 4,614 / 4,633 | 1,245 / 1,245 |
| 50 | 8 | 323 / 345 | 198 / 198 | 4,314 / 4,145 | 1,241 / 1,241 |
| 200 | 4 | 472 / 476 | 491 / 470 | 37,405 / 44,370 | 32,500 / 28,611 |
| 200 | 8 | 496 / 449 | 516 / 672 | 37,936 / 30,095 | 39,601 / 33,184 |

With 200 bodies and budget eight, physical-only runs sampled 1,159 /
1,176 barrier contacts. Updating the mesh directed more traffic through
the other passage. Faster replanning did not ensure faster completion.

#### Selective transfer under the same barrier schedule

Mode 3 writes accepted transfers at closure and reopening to slots 40
and 41. The benchmark checks every old handle is closed, every accepted
transfer is live, all replan waits match the FIFO budget, and 20 of the
first 40 active paths transfer on both hosts. The two populations can
diverge before reopening because queued bodies slow down. Each row below
uses 200 Rapier bodies. Numbers are Linux / Chromium 156 from one run.

| Plans/tick | Mode | Replans | Carried | Worst pause in ticks | Total paused body-ticks | Last tick |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 4 | Full | 211 / 218 | 0 / 0 | 42 / 44 | 3,750 / 4,052 | 491 / 470 |
| 4 | Selective | 103 / 104 | 114 / 117 | 20 / 20 | 860 / 880 | 467 / 459 |
| 8 | Full | 209 / 207 | 0 / 0 | 21 / 20 | 1,781 / 1,740 | 516 / 672 |
| 8 | Selective | 105 / 103 | 104 / 103 | 10 / 10 | 426 / 406 | 490 / 538 |

At budget four the selective close took 0.59 / 3.20 ms and reopening
2.98 / 4.10 ms, including synchronous validation but excluding the
subsequent carry calls. The full update took 0.64 / 0.90 and 2.07 / 1.40
ms respectively. Prefer full invalidation when the update spike matters
more than queue delay or routing policy has changed.

All 200 bodies finished without contacting the temporary barrier. At
budget four the selective runs recorded 37,160 / 36,908 pair contact
samples, up from 32,500 / 28,611 with full invalidation. At budget eight
the counts fell from 39,601 / 33,184 to 28,599 / 29,580. Minimum selective
center spacing ranged from 0.282 to 0.286 m. Carrying a corridor does
not guarantee clearance from other moving bodies. The application still
chooses the velocity, admission schedule and contact response.

## Congested approach benchmark

After the build run `python3 examples/lockgate/crowd.py`. It calls the
same Blood export on Linux and in Chromium and reports all 12 counters
plus total and average time. It uses the same recipe as the live demo.
The benchmark measures the approach to the bridge only. Reaching X 12
retires a body before the off-mesh link. The live demo above covers
physical traversal and acknowledgement.

The caller sets the number of dynamic Rapier balls (2–200), the substep
count (1–32) and the steering blend (0–1). This benchmark uses a horizontal
zero-gravity slice with physical boundary rails. Bodies start as a dense
grid west of the wall. They split around it, converge toward the same
Detour link and press against the closed gate for up to 145 steps.
Every 40 ms the app reads one physical snapshot, updates one retained
route per active body, and commands planar velocity. It uses a stable
nearest-12 selection within 1.2 m. It uses the same index as the bridge test.
The 50-body comparison disables steering with blend zero while retaining
physical collision response and route following. None of these rules are
installed by the SDK.

Gate, wall and pair counts sample touching pairs at step boundaries.
Clipped counts body steps with over twelve candidate neighbors. Stalled
counts post-initial body steps below 0.1 m/s. Separation is the smallest
sampled center distance among active bodies. Values below the 0.30 m
diameter indicate overlap. These samples do not bound substep penetration.
The test checks arrivals, gate closure, congestion, separation and broad
agreement in arrival times and counts. It allows individual trajectories
and contact order to diverge across floating-point targets.

The original full-scan Linux x86-64 and Chromium 156 run gave the following results.
The indexed rerun reproduced all twelve counters for each case on each target. Pairs
of values show Linux / Chromium. All bodies reached the intake exit.

| Bodies | Substeps | Blend | Last step | Minimum center distance (m) | Mean ms per step |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 8 | 0.45 | 165 / 165 | 0.294 / 0.294 | 0.35 / 2.00 |
| 50 | 8 | 0 | 173 / 173 | 0.272 / 0.272 | 0.97 / 1.87 |
| 50 | 8 | 0.45 | 174 / 175 | 0.283 / 0.288 | 1.50 / 3.09 |
| 200 | 2 | 0.45 | 245 / 247 | 0.243 / 0.235 | 3.00 / 6.45 |
| 200 | 8 | 0.45 | 263 / 262 | 0.281 / 0.276 | 4.08 / 6.88 |

The eight-substep 200-body case recorded 54,150 / 53,565 pair contact
samples and 35,167 / 35,218 route updates. The 12-neighbor cap applied
on 34,036 / 33,973 updates. Increasing substeps reduced the deepest
sampled overlap but also delayed the final arrival. In the 50-body cases
steering improved minimum spacing while increasing time spent nearly
stationary. Timing covers a synchronous export call including route
creation and cleanup. Native builds its mesh inside the call. Browser
mesh adoption and module loading happen before timing. These averages
exclude audio and drawing and cannot predict the worst frame time.

## Dependencies

The demo consumes existing bindings without modifying the physics backend.
See [Rapier 0.22.0](../../backends/physics-rapier/reuse.json),
[Recast and Detour 1.6.0](../../packages/nav/reuse.json),
[recast-navigation-js 0.44.0](../../backends/nav-web/reuse.json), [SDL](../../backends/audio-sdl/reuse.json) and the
[Blood and Bloodshot audio provenance](../../packages/audio/reuse.json)
for pinned versions, upstream files and licensing.
