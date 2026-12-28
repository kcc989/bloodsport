# Test a playable application

From the checkout, use `tools/cli/bloodsport describe` to list players.
Players use JSON suites with commands, named scenarios and expected
observations. See `record_suites` for the filename mapped to each live player. A suite cannot select an executable.

## Exercise a native window on Linux

Build [Launch](../../../examples/interactive-platform/README.md) with its
native toolchain, including SDL2 and bgpu. Install Xvfb, xwininfo,
libX11, libXtst and Python Pillow with XCB support.

```sh
examples/interactive-platform/native.sh --build
cli=tools/cli/bloodsport
player=tools/cli/players/launch-x11
mkdir -p target
echo '[{"tick":1,"stream":"window.width","within":[639,641]}]' > target/width.json
"$cli" play --adapter "$player" --suite "$player.json" --scenario jump \
  --assertions target/width.json --evidence target/window
"$cli" replay target/window/trace.json --adapter "$player"
python3 tools/cli/test_window.py
```

The adapter starts a private, cookie-authenticated Xvfb display with TCP
disabled. It sends Space, focus changes, a mouse click and Escape to the SDL
application there. The test observes the title, classifies the triangle from
window pixels and checks clean shutdown. There is no image after shutdown.
The screenshot time can vary. Replay compares semantic observations.

## Collect web evidence

Install Python Playwright and Pillow and set CHROMIUM if the browser is
outside /usr/bin/chromium. The fixture requests SwiftShader.

```sh
examples/interactive-platform/build.sh
examples/relay/build.sh
tools/cli/bloodsport play --adapter tools/cli/players/relay \
  --suite tools/cli/players/relay.json --scenario delivery --evidence target/web
python3 tools/cli/test_play.py
```

## Register your own checks

Pass a trusted adapter and suite by path from any working directory. The
[adapter protocol](../README.md#structured-replay-and-restoration-v2)
carries commands and observations. One zero-based tick here is one action.
When BLOODSPORT_PLAY_FRAMES is set, the adapter may save PNGs named
`0000.png`, `0001.png` and so on in that directory. See [transport.py](transport.py)
for the shared observation and screenshot callback.

Run `bloodsport schema play-assertions` for the JSON format. Supplemental
assertions append to the suite's checks. Use `values` for the exact ordered
list on a registered stream, including an empty list for no events, or
`within` for one numeric observation between inclusive bounds.

Choose a fresh directory for `--evidence` (up to 64 actions). Open
`timeline.html` locally for screenshots, observations and the earliest failed
input. Inspect `checks.json` for actual values and PNG digests. Re-run
`play` with the saved `case.json` and original scenario to check behavior.
`--on-failure` alone saves only failed assertions with a text timeline.
An interrupted adapter may leave partial images without a validated trace.
Keep evidence private until reviewed.

## Replay a pendulum between Chromium and the native solver

Build the [physics sandbox](../../../examples/physics) with the Rust, Wasm
and Blood toolchains. Both adapters read the same suite. The browser clicks
the real step and impulse controls. The native adapter uses the terminal
host's loader and calls the same Blood exports through its Python bindings.

```sh
examples/physics/verify.sh --web
cli=tools/cli/bloodsport
players=tools/cli/players
"$cli" play --adapter "$players/sandbox" --suite "$players/sandbox.json" \
  --scenario impulse --evidence target/pendulum
"$cli" replay target/pendulum/trace.json --adapter "$players/sandbox-native"
"$cli" inspect target/pendulum/trace.json --stream sim.changed
```

The suite probes an invalid body, applies an X impulse to body 2, takes
12 fixed steps, then restores the original graph. To test another sequence,
copy the suite and provide `"observe"`, `"reset"`, `{"body":2,"impulse":0.05}`
or `{"step":12}` commands. Each step command allows 1–60 ticks. Body indices
range from 0 to 255, impulses from −100 to 100. Exact replay compares
acceptance, frame, line count and whether geometry changed since load.
The browser compares canvas images and native compares wireframe vertices.
Agreement on those observations does not establish full solver or image parity.
The native adapter produces no screenshots.

## Stress an application input queue

Build the platform probe from the checkout root. Its test holds Space with
repeat, drops and restores focus, dispatches 513 synthetic key pairs in one
browser task and taps the canvas. Check the four early queue drains and
all 514 press and release events, including the focus-loss release.

```sh
out=target/platform-only/web
mkdir -p "$out"
cp examples/platform-only/index.html backends/platform-web/host.js "$out"
blood build platform_web --emit cdylib --target wasm32-unknown-unknown -o "$out/button.wasm"
tools/cli/bloodsport play --adapter tools/cli/players/input-probe \
  --suite tools/cli/players/input-probe.json --scenario backlog --evidence target/backlog
python3 tools/cli/test_apps.py
```

The last test requires both builds above. The included adapters write
`profile.json` with `--evidence`. Use `slowest_tick` to find the corresponding
input in the timeline. Each `action_ns` measures host elapsed time through
observation, including input dispatch, waits and readback. `screenshot_ns`
measures the separate capture callback or is null. These samples are outside
replay hashes and cannot establish solver throughput or GPU execution time.

## Check numeric poses and contacts

After `examples/physics/verify.sh --web`, build the isolated
[terrain probe](terrain/build.py). It compiles the existing sandbox Blood
exports with a read-only [measurement function](terrain/read.blood.in).
The generated HTML copy selects the terrain graph and registers the reader
in the sandbox module. Browser steps use the page's Step button. Native
steps use the same sandbox control operation. Both read the live world.

```sh
python3 tools/cli/players/terrain/build.py
cli=tools/cli/bloodsport
p=tools/cli/players
"$cli" play --adapter "$p/terrain-web" --suite "$p/terrain-web.json" \
  --scenario landing --evidence target/landing
"$cli" inspect target/landing/trace.json --stream contact.separation
"$cli" replay target/landing/trace.json --adapter "$p/terrain-native"
python3 tools/cli/test_terrain.py
```

Each input selects body 2 or 3 and surface 0 or 1 by graph index. Advance
0–60 steps before observing. Zero steps samples another pair at the same
frame. `pose.*` contains world position and quaternion components.
`contact.count` counts solver contact points between the primary colliders.
The first point supplies signed separation and the surface-to-body normal's
Y component. Both streams are absent for an empty contact patch.

Use `values` for exact checks and `within` for one inclusive absolute interval.
Tolerance applies only to that assertion. Replay checks exact observations.
To reproduce a deliberately too-tight penetration bound, use fresh paths.

```sh
echo '[{"tick":2,"stream":"contact.separation","within":[-0.0001,0]}]' > target/strict.json
"$cli" play --adapter "$p/terrain-web" --suite "$p/terrain-web.json" \
  --scenario landing --assertions target/strict.json --on-failure target/failure
"$cli" play --adapter "$p/terrain-native" --suite target/failure/case.json \
  --scenario landing --on-failure target/native-failure
```

Both commands should report the same mismatch at input 2. Review
`checks.json` for actual values. Compare `adapter_sha256` and `provenance`
in each `trace.json` to identify the graph, native library or Wasm binaries,
shared adapter code, generated HTML and runtime versions. Provenance describes
the run and does not prevent replay on a different build. A custom adapter
may supply a JSON object named `provenance` on its first step, up to 16 KiB
in canonical JSON. Use public build metadata and file digests only.

## Compare all solver contact points

Rebuild the terrain probe before using the v2 suite. Each command with
`"full":true` emits `contact.manifolds` as an array of nonempty groups.
Each point has position `x,y,z`, normal `nx,ny,nz`, signed separation,
friction and restitution. Points are sorted by those fields in that order,
then groups by their sorted contents. The scalar summaries use the first
sorted point. Existing v1 inputs without `full` retain solver-order
summaries for exact replay.

```sh
"$cli" play --adapter "$p/terrain-native" --suite "$p/terrain-web.json" \
  --scenario landing --evidence target/landing-native
"$cli" manifolds target/landing-native/trace.json target/landing/trace.json \
  --graph terrain.bpsc --output target/contacts
```

The graph digest under `provenance.sha256`, application, schema and inputs
must match. The fixed terrain graph and body/surface indices identify the
same primary collider pair within this scenario. The backend enumerates
manifolds afresh, so the reader uses those numbers only to group points at
one instant. This comparison cannot track a point across frames.

The comparator checks `sim.frame`, `contact.count` and `contact.manifolds`
for up to 64 observations of 64 points each. It ignores ordering and
preserves group membership and multiplicity. Exact comparison is the
default. Use `--atol 0.000001` only when the same absolute bound is
appropriate for **each** of the nine fields. Matching is one-to-one at both
levels, including ambiguous matches. Frame and counts remain exact. Pose,
other streams and hashes are checked separately by replay.

Open `timeline.html` for the first failed input and the expected and
observed contact groups. `comparison.json` retains trace digests, build
provenance, exact versus accepted status and the selected tolerance.

## Record live actions

Use the web dependencies above and build Relay. Run from a checkout on
Linux with a new output directory. The player opens one local headless
Chromium session. You can type the JSON lines individually or pipe them
from a program that reads each response before choosing the next action.

```sh
examples/relay/build.sh
cli=tools/cli/bloodsport
player=tools/cli/players/relay-live
"$cli" record --adapter "$player" --suite "$player.json" --output target/trip <<'JSON'
{"input":"observe"}
{"input":"route"}
{"input":"pause"}
{"op":"get"}
{"input":"resume"}
{"input":"key-jump","expect":[{"stream":"mission.jumps","values":[1]}]}
{"input":"reset"}
{"op":"finish"}
JSON
"$cli" inspect target/trip/trace.json --stream mission.status
"$cli" replay target/trip/trace.json --adapter "$player"
"$cli" play --adapter "$player" --suite target/trip/case.json --scenario session
python3 tools/cli/test_record.py
```

Without a Relay build, `python3 tools/cli/test_record.py Local` checks the same
protocol with a small local player.

The first stdout line announces `ready`, protocol `bloodsport.record.1`,
schema, actions and limit. Keep stderr separate. Each input returns one
`sample` with observations, checks, state hash, PNG filename and SHA-256.
`get` reads the latest cached sample, initially null. Use `observe` for a
fresh frame. Only inputs advance the action index. Finish explicitly or
close stdin after at least one input. The 64th input ends the session
automatically. Wait for `finished` and process exit before consuming files.

Relay exposes its own milestones. Space starts the route and pauses at the
crossing, Resume continues, J or the Jump button delivers the parcel, and
Reset returns to Ready. A request in the wrong state reports
`action.accepted=false`. No game state is injected. Compare `mission.tick`
across pause and resume to verify the simulation stayed still. Replay
compares the recorded semantic state at these checkpoints. It starts from
the beginning and does not compare pixels, timing or driver identity.

### Diagnose a failing check

Use a fresh directory and replace the key-jump line with
`{"input":"jump","expect":[{"stream":"mission.jumps","values":[2]}]}`.
The real button generates one jump. The failing sample returns immediately,
so you can inspect it or keep recording before finishing. Expect exit 1,
`failure.json` and a first-failure link in `timeline.html`. Compare expected
and actual values in `checks.json`. Use the same two commands above with
the new directory. Replay should verify the trace and play should fail
the saved check. Use `--name` to change the default scenario name `session`.

The timeline links to local screenshots. Check their hashes against
`checks.json`. The Relay trace records Chromium version, requested
SwiftShader configuration, adapter digest and hashes of runtime files.
`profile.json` separates action-to-observation time from screenshot time.
These durations include host waits and cannot establish GPU throughput.
Review captures before sharing. Invalid requests and player errors abort
the session and can leave partial output. Discard incomplete directories.

### Register another application

1. Write a sibling suite like [relay-live.json](relay-live.json). Give it
   a unique application name and a typed `trace_schema`. Map each named
   input in `record_actions` to one or more checks without ticks. The
   controller assigns ticks and appends optional per-input checks. Allow
   up to 64 actions, 64 checks per input and 64 KiB per request.
2. Pass your trusted executable explicitly. The CLI launches it with
   `--interactive`. Flush the initial hash and then consume one canonical
   JSON string per line until EOF. For each command, save a numbered PNG
   under `BLOODSPORT_PLAY_FRAMES` before flushing the standard adapter
   checkpoint, snapshot and streams as one line. Each response has a
   45 second deadline and 256 KiB limit. Each PNG must stay unchanged,
   at most 8 MiB and 16,777,216 pixels. The controller uses Pillow.
3. Keep the batch path for play and replay. Use the same observation
   function for both paths, as in [relay-live](relay-live) and
   [browser.py](browser.py). Wait for application-defined stable states
   before sampling. Scripts can discover bundled registrations via
   `describe` under `record_players`. External projects pass their own
   paths directly. Recording is a local CLI operation outside read-only MCP.

## Replay a native recording in a browser

Use the Linux window and web prerequisites above. Launch exposes the same
`launch.checkpoints.v1` streams on both hosts through [one shared
suite](launch-live.json). Each host runs the existing application and uses
its own window system. Start with fresh output paths.

```sh
examples/interactive-platform/native.sh --build
examples/interactive-platform/build.sh
cli=tools/cli/bloodsport
native=tools/cli/players/launch-live
web=tools/cli/players/launch-live-web

cat > target/jumps.jsonl <<'JSON'
{"input":"settle"}
{"input":"space"}
{"input":"pause"}
{"op":"snapshot","tick":1}
{"input":"resume"}
{"input":"click"}
{"input":"settle"}
JSON

"$cli" record --adapter "$native" --suite "$native.json" --output target/sdl < target/jumps.jsonl
"$cli" replay target/sdl/trace.json --adapter "$web"
"$cli" record --adapter "$web" --suite "$native.json" --output target/browser < target/jumps.jsonl
"$cli" replay target/browser/trace.json --adapter "$native"
python3 tools/cli/test_live_window.py
```

The native player directs XTest key, focus and button events only to a
private authenticated Xvfb display. It reads the SDL title and samples
the window pixels. The browser player uses Space, blur, Tab and a canvas
click, then reads the page status and canvas pixels. After pause, use
resume before sending another action. Finish or close stdin to shut down.
The hosts own their running clocks. Use settle before a second launch to
wait for landing. Inputs sent mid-jump can depend on operator delay.

Open either `timeline.html` to see the actual frames. The players store
the same pixels used to classify ground and air. A paused frame is marked
inactive because its pose depends on when focus changed. Each trace
records host and build hashes separately. Replay checks action, status,
position, streams, hashes and semantic snapshots from the beginning.
The window size, exact trajectory, pixels and elapsed times can differ.
These snapshots describe the visible scene and cannot resume the solver.

### Stop and inspect a checkpoint

Live snapshot requests read any already recorded zero-based action without
advancing the trace. To end automatically after the first match, use a
single JSON play assertion without a tick. This works for any registered
stream. Use `values` for an ordered exact match or `within` for a closed
interval on one numeric value. No expressions or application code run
during offline inspection.

```sh
air='{"stream":"scene.position","values":["air"]}'
"$cli" record --adapter "$native" --suite "$native.json" --output target/air \
  --breakpoint "$air" < target/jumps.jsonl
"$cli" inspect target/sdl/trace.json --timeline --ticks 1:4
"$cli" inspect target/sdl/trace.json --breakpoint "$air" --ticks 2:5
"$cli" inspect target/sdl/trace.json --snapshot 4
```

Recording ends after Space at input 1. Any remaining requests are ignored.
Each sample reports a boolean `breakpoint` when enabled. Read the final
`breakpoint_tick` and `breakpoint.json`. A null tick means no match before
the session ended. A breakpoint controls capture length and never replaces
a required test assertion. Check the count of recorded actions before
using the exported scenario.

Offline `--timeline` prints a JSON line per action for v2 traces. Offline
`--breakpoint` searches the inclusive interval, returns the first matching
row with its post-action snapshot, and exits nonzero on no match. The
example skips the first jump and finds the mouse launch at input 4. Use
the corresponding `0004.png` to check the frame and `checks.json` for its
digest. All recording operations are local. MCP remains read-only.

## Record physics and rendered frames together

Build the terrain probe as above. Install Pillow and Playwright for these
commands, plus the optional [MCP dependencies](../MCP.md) for the test.
Use a new directory per run. Both hosts observe ball 2 over surface 0.

```sh
examples/physics/verify.sh --web
python3 tools/cli/players/terrain/build.py
cli=tools/cli/bloodsport
p=tools/cli/players
for host in native web
do
  "$cli" record --adapter "$p/terrain-$host" --suite "$p/terrain-web.json" \
    --fps 30 --frames 30 --output "target/flight-$host" > "target/$host.jsonl"
done
"$cli" replay target/flight-native/trace.json --adapter "$p/terrain-web"
"$cli" replay target/flight-web/trace.json --adapter "$p/terrain-native"
"$cli" manifolds target/flight-native/trace.json target/flight-web/trace.json \
  --graph terrain.bpsc --atol 0 --pose-atol 0 --output target/flight-comparison
python3 tools/cli/test_film.py
```

To drive the application interactively, omit both rate options. The
following local commands apply a horizontal impulse, take steps, read an
earlier snapshot and stop. Only named actions in the suite are available.

```sh
"$cli" record --adapter "$p/terrain-native" --suite "$p/terrain-web.json" \
  --output target/probe <<'JSON'
{"input":"observe"}
{"input":"push-step"}
{"input":"ten"}
{"op":"snapshot","tick":1}
{"input":"pair","expect":[{"stream":"sim.frame","values":[13]}]}
{"op":"finish"}
JSON
```

Each action records simulation frame, position, quaternion, contact count
and full grouped contact points with one 1200 × 540 image. The native
debug renderer draws the live Blood sandbox's collider segments with
Pillow. Chromium uses the sandbox Apply and Step handlers and reads only
its own canvas. Its PNG preserves canvas transparency. No desktop, other
tabs or browser chrome are captured. Frame content and antialiasing can
differ. Compare numeric results using the shared graph and inputs.

`--pose-atol 0` adds exact comparison of all seven pose components. Omit
it to compare only simulation frame and grouped contacts. Nonnegative
absolute tolerances for pose and contact fields are independent. Pose
components use their recorded signs, including quaternion signs.
`comparison.json` identifies the first failing action and reports expected
and observed pose values and absolute errors. Tolerances never apply to
input sequences, frame indices, graph digest or contact grouping. The
sandbox allows a brief impact dip to 0.27 for the ball of radius 0.30.
The separate landing test checks settled height more tightly.

### Measure a sequence

Supply both `--fps 30` or `--fps 60` and `--frames 1..64` to run the
suite's registered sequence without reading stdin. The suite maps each
rate string in `record_sequence` to two named actions, first and repeated.
Terrain applies a 0.15 X impulse once. At 60 it steps once per image, at
30 twice. Both 60 images at 60 and 30 images at 30 end at solver frame
60. Use the same rate when comparing across hosts.

Keep stdout draining. `sequence.json` reports request times, player
acknowledgements after PNG writes, deadlines and late times in monotonic
nanoseconds. Frame 0 is requested immediately. Frame i is due at the end
of slot i. A late frame never skips a simulation step. The report includes
PNG hashes, decoded RGBA hashes, state hashes and a digest of the trace.
The rate denominator is the larger of elapsed time and the nominal length
of the captured slots. Setup, teardown and final offline decoding are
excluded. These are delivery measurements on this machine. They do not
measure display refresh or GPU throughput.

Inspect `late_frames`, `max_gap_ns`, `distinct_frames` and `all_slots_met`
before reporting cadence. A high average can include bursts after missed
deadlines. Use `--require-cadence` for exit 1 if any requested slot is
late, missing (including an early breakpoint) or repeats earlier decoded
pixels. A stationary application can intentionally produce duplicates.
Without the flag, rate and uniqueness are diagnostic. Assertion failures
still cause exit 1. Review `timeline.html` before sharing any recording.

## Pipeline terrain canvas readback

After [building the terrain probe](#record-physics-and-rendered-frames-together),
run the following from the checkout. Use fresh output directories. The first
command requests 30 live slots and exits 1 if any deadline or distinct-frame
check fails. Inspect its final JSON line even on failure.

```sh
cli=tools/cli/bloodsport
player=tools/cli/players/terrain-web
"$cli" record --adapter "$player" --suite "$player.json" --pipeline 3 \
  --fps 30 --frames 30 --require-cadence --output target/live > target/live.jsonl
tail -1 target/live.jsonl
"$cli" export-session --session target/live --inputs-from "$player.json" \
  --output target/actions
"$cli" record --adapter "$player" --suite "$player.json" --pipeline 3 \
  --fps 30 --inputs target/actions/inputs.json --offline --output target/offline \
  > target/offline.jsonl
"$cli" replay target/offline/trace.json --adapter tools/cli/players/terrain-native
python3 tools/cli/test_pipe.py
```

`describe` lists `pipeline_players`. The player captures only the application's
1200 × 540 canvas. A private browser context intercepts the four local
application asset requests and rejects other page requests. No listening
server is needed. The player warms PNG encoding with the initial picture
and verifies the solver is still at frame zero. It uses the same browser
rendering flags as the sequential recorder.

Use `--pipeline 2`, `3` or `4` for the maximum number of unacknowledged
inputs. Depth two uses immediate PNG encoding on the application canvas
and overlaps transfer with controller work. Try it first for low latency.
Depth three queues asynchronous Blob encodes. Depth four transfers
snapshots to one dedicated browser worker for OffscreenCanvas PNG encoding
and base64 conversion. The worker receives only the canvas bitmap and
request index. Its jobs share the four-slot limit through ordered disk write.
Worker scheduling and bitmap transfers can add latency. Compare the methods
on your host before choosing one. The terrain trace records the requested driver
and actual readback method. Each `profile.json` sample links the simulation
frame to the PNG digest and byte count. Browser phase durations in ms cover
the input handler, canvas encode and any Blob conversion. Worker encode
time includes snapshot, dispatch and return overhead. The host interval
in ns includes the ordered file write. These times overlap and cannot be
summed. Only the controller's live deadlines determine cadence.

Simulation steps and numeric observations happen in order. Canvas
snapshots are taken before advancing again. PNG encoding and transfer can
overlap the next step. The player writes each PNG before acknowledging its
input, even if a later encoding finishes first. The controller waits for
an acknowledgement before reusing a slot. Full queues can delay dispatch.
Breakpoints require single-input delivery. Omit `--pipeline` when debugging
a breakpoint or using the interactive JSON lines API.

### Read latency and reproduce actions

Use `sequence.json` to compare latency and throughput separately.
`latency_ns` runs from submission through the controller receiving the
ordered reply. The p50 and p95 fields use nearest ranks. Live deadlines
are still relative to the start of the sequence, so queue delays count.
A recording can contain 60 distinct images in one second and miss
individual 60 Hz deadlines. Check `all_slots_met` before reporting cadence.

Offline mode executes the same plan with no scheduled waits. It records
elapsed and per-request times, omits delivery rates and deadlines and
rejects `--require-cadence`. The plan rate selects actions when using
`--frames`. For `--inputs` it labels the plan and never changes actions.
Supply a JSON array of 1–64 registered names up to 64 KiB instead of
`--frames`. For example, `["observe","push-step","ten","pair"]` ends
at solver frame 13. Unknown names are rejected before player launch.
Only the explicitly chosen adapter runs. Inputs cannot name an executable.
Replaying inputs reapplies the selected suite's default checks. Use
`play --suite DIR/case.json --scenario session` with the original trusted
adapter to repeat any extra assertions.

### Export reviewed evidence

```sh
"$cli" export-session --session target/live --output target/summary
"$cli" export-session --session target/live --output target/reviewed \
  --include-frames --inputs-from "$player.json"
```

The default writes only `manifest.json` with action indices, failure flags,
dimensions and decoded visible pixel digests. No execution, stream values,
paths, screenshots, action names, logs or raw snapshots are included.
The exporter verifies numbered PNG hashes against `checks.json` and refuses
linked evidence files. It reconstructs optional frames without PNG metadata
or hidden color under fully transparent pixels. `--inputs-from` requires
matching application, schema and registered names. The manifest records
SHA-256 for each optional exported file. No other files are copied.

Inspect pictures and names before sharing. Visible private content stays
visible. Digests can reveal matches with known images. This projection
cannot authenticate a sender or replace the original trace. Keep original
timings, checks and build provenance for local diagnosis. Export operates
locally and adds no MCP operations.
