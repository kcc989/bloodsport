# Bloodsport developer CLI

## Choose a workflow

Run `tools/cli/bloodsport` from a trusted checkout. Keep your app in a
separate directory. For a complete graphical exercise, start with
[Diagnose and repair a jump](walkthrough/JUMP.md). One command installs
a source-kit app, compares Linux and Chromium, introduces a regression,
inspects it and verifies the repair against recorded inputs.

| Goal | Start here |
| --- | --- |
| Install tools and choose packages | [SDK prerequisites](../../docs/SDK.md) · [Source kit and API discovery](walkthrough/README.md) |
| Give an agent a task | [Agent guide](skills/bloodsport/SKILL.md) · [Failure reports](#report-failures-to-an-agent) · [Read-only MCP](MCP.md) · [Pinned timelines](MCP.md#read-a-pinned-live-timeline) |
| Build an independent app | [Night Rail](rail/README.md) · [Record and replay controls](rail/PANEL.md) · [Standalone physics](walkthrough/PHYSICS.md) · [Afterglow motion and audio](afterglow/README.md) |
| Record and inspect gameplay | [Record, replay and compare a meter](recording/README.md#start-a-meter-app) · [Playable scenarios](#drive-playable-scenarios) · [Local inspector](#local-live-inspection) · [Capture a frame](#capture-the-exact-failing-frame) |
| Reproduce a regression | [Train breakpoint exercise](rail/DEBUG.md) · [Compare builds](DIAGNOSE.md) · [Compare browser and Linux](DIAGNOSE.md#compare-a-browser-host-with-linux) |
| Check application rules | [Audit telemetry](AUDIT.md) · [Explore legal actions](SEEK.md) · [Branch a physics save](REWIND.md) |
| Register your own adapters | [Renderer](#register-a-renderer) · [Observations and input](#register-observations-and-input-scenarios) |

## Commands in Blood

The commands are moving from Python to Blood. The Blood program is in
[`app`](app). `tools/cli/bloodsport` builds it into `target/bloodsport-cli` on
first use and after a source change. These commands need only Bash and Blood
with its linker:

| Command | In Blood | Still in Python 3.10+ |
| --- | --- | --- |
| `api` | Packages, examples, search and symbols | `--guide` |
| `new` | `minimal`, `observable`, `decisions` and `rail` | `graphics`, `physics`, `--kit`, `--recorder` |
| `check` | Built-in examples and projects | None |
| `test` | Built-in examples and projects, `--scenario` with its options | Browser projects |
| `run` | Native and observable projects, built-in examples, `--adapter` | Browser projects |
| `describe` | `--project` | The list of all registrations |
| `doctor`, `build`, `bench` | Native and observable projects | Browser projects |
| `seek` | Native and observable projects | Browser projects |
| `audit` | Observable projects | Browser projects, `--runtime` with its options |
| `diagnose` | Observable projects, `--recorded` | Two projects with browser and native hosts |
| `compare` | Captures | `--sweeps` with its options |
| `record` | Sessions and sequences | `--sweep` with its options |
| `reduce` | `--bundle` | `--sweeps` with its options |
| `replay`, `fuzz`, `session`, `play` | All | None |
| `diff`, `summarize`, `scenario`, `sample`, `schema`, `capture`, `export-session`, `manifolds` | All | None |
| `inspect` | Saved traces | Recorder directories |

All other commands are in [`commands.py`](commands.py). Both programs use the
same command line, exit codes and `--diagnostics` report. The launcher asks the
Blood program (`--route`) which one has the command.

To move a form, change `is_moved` in `app/main.blood`, and delete the Python
version when no other command uses it. Run `blood test tools/cli/app`,
`python3 tools/cli/test_api.py` and `python3 tools/cli/test_projects.py`.

## Report failures to an agent

Put `--diagnostics NEW.json` **before** the command. Keep the compiler's
stdout and stderr alongside it for the complete original messages.

```sh
cli="$PWD/tools/cli/bloodsport"
work=$(mktemp -d)
"$cli" new "$work/app"
"$cli" --diagnostics "$work/result.json" build --project "$work/app" --target web --output "$work/out"
cat "$work/result.json"
# This starter uses native stdio. The report suggests this retry.
"$cli" build --project "$work/app" --target native --output "$work/out"
"$work/out/starter"
```

The sidecar uses `bloodsport.diagnostics.1` (see `describe`). It includes
`command`, original absolute `project` when selected, numeric `exit`,
`code`, `details`, optional `message` and an ordered `recovery` list of argv
arrays. Review suggestions before running them. They can build or run
local code and assume a trusted checkout, project and unused output names.
The CLI never executes recovery commands itself. Keep reports local as
they may contain file paths, probe results or error text.

| Code | How to use the result |
| --- | --- |
| `missing_package`, `invalid_kit` | Check requested packages and pack flags. Repack from the intended trusted checkout revision, then create a new app. |
| `probe_failed`, `missing_file` | Repair the named dependency or file and repeat the probe. |
| `compiler_failed` | Read the tool, operation and exit status. Fix the original compiler diagnostic, then repeat the checks and the original command. |
| `unsupported_host`, `unsupported_capability` | Choose a supported target or inspect the app registration. |
| `invalid_json` | Look at the line and column. A malformed run input also includes its path and a syntax check. |
| `scenario_failed` | Inspect the stream, assertion rule and tick. Run the named case again after repair. |
| `invariant_failed` | Read the first failing seed and report. For a saved candidate case, replay before edits and recheck after repair. A successful reproduction still exits 1. A failed reference gets no invented replay case. |
| `replay_diverged` | Inspect `details.tick` and `streams` when present. Review the recovery argv for a checkpoint replay, a diagnosis using saved inputs, or [audit replay and recheck](AUDIT.md#locate-a-changed-public-failure). |
| `invalid_schema`, `stale_schema` | Check the declared stream types, snapshot and invariant registration against the recording. |
| `stale_artifact` | For source-kit physics `rewind` and native `seek`, rebuild into a fresh folder and update `--build`. The receipt checks the kit, target and application/solver bytes. It cannot authenticate a build or detect source edits since compilation. |

Success uses `ok`. Other errors may return `invalid_request`,
`process_failed` or `command_failed`. The sidecar preserves existing exit
codes, including audit's 2 for invalid requests. It is created exclusively
after argument parsing and filled when the command finishes. Parsing errors,
an unavailable report path or a killed process can leave no usable report.
Use a separate path outside the project, input and output trees.

Run `python3 tools/cli/test_diagnostics.py` with the physics and browser
toolchains to exercise recovery on all six starters, including deliberate
compiler errors, native and browser invariant replay and damaged builds.

[Compare independently built projects](AUDIT.md#compare-two-builds-on-the-same-registered-actions)
on the same named actions with `audit --runtime --against`. Pin the reference
receipt to check a candidate repair or screen for a timing-only change.
Use [registered phase profiles](AUDIT.md#profile-registered-phases-across-builds)
to locate a slowdown by input and host boundary.
[Instrument a Blood step](AUDIT.md#measure-work-and-waits-within-a-step)
to distinguish specific work and wait intervals.
[Run the source-kit physics experiment](AUDIT.md#profile-a-source-kit-physics-application)
to compare solver and sensing time and estimate native marker overhead.

[Reduce a supervised failure](AUDIT.md#reduce-supervised-runtime-failures)
with `audit --runtime` to reproduce a registered app fault from a seeded
sequence. Timeouts and inconsistent outcomes produce diagnostic reports
without a verified replay case.

## Bound an application trial

```sh
cli="$PWD/tools/cli/bloodsport"
lab=$(mktemp -d)
"$cli" new "$lab/app" --template observable
"$cli" --diagnostics "$lab/run.json" run --project "$lab/app" --isolated \
  --timeout-ms 1500 --record "$lab/trace.json"
"$cli" --diagnostics "$lab/check.json" replay "$lab/trace.json" \
  --project "$lab/app" --from-tick 1 --timeout-ms 1500
```

`run`, `replay` and `audit` accept 100–120000 ms per trial. See
`describe.trial_limits` for adapter caps. The deadline covers a child execution
or a controlled page trial. Compilation, browser startup, teardown and other
trials in a suite are separate. A slow consumer of CLI output can also delay
the command. Defaults are 30 seconds for headless adapters and 3 seconds for
native audits. Controlled browser audits default to 20 seconds. Use
`audit --project APP --backend web --steps 3 --output NEW --timeout-ms 4000`
for a finite registered browser exercise. Interactive web serving stays open.
For raw native programs, specifying the timeout selects a noninteractive
trial with empty stdin. Without it plain native programs retain terminal I/O.

| Diagnostic code | What to inspect |
| --- | --- |
| `application_crash` | Native signal number or a crashed browser page |
| `application_exit` | Nonzero child exit status |
| `application_timeout` | Trial deadline, including a process still running after closing its pipes |
| `output_limit` | Offending channel and byte limit |
| `malformed_stream` | First incomplete, invalid or unexpected response |
| `browser_error` | Controlled page or host exception |

`details.last_confirmed_tick` is the zero-based input index of the last fully
validated response in this invocation. It is null before any response is
confirmed. A timeout can occur after the final valid row. An absent tick
cannot establish which instruction or input caused the fault. The numbered
audit seed and trial input count help distinguish repeated samples. Review
`recovery` before running the argv against the same local project, executable
and inputs. Retries omit recording and live streams. Collect fresh evidence
separately after a repair. An interrupted run leaves no successful trace.

Native adapter output is drained incrementally. Trial caps are 64 MiB stdout,
1 MiB stderr and 16 MiB per line. Native stdio search and audit use 16 MiB
stdout, reduction uses 32 MiB, and the controlled native audit driver uses
256 KiB. Compiler diagnostics remain available. Child stderr is counted and
discarded. Failure details exclude response payloads, snapshots, stderr and
page messages. A requested live stream can still print its subscribed values.
Browser audits transfer only registered numeric invariant fields and progress
counters for each response. Full local recordings may be private.

Linux launches each supervised child in a fresh session. The CLI keeps its
leader unreaped until cleanup, kills remaining members of that process group
on every exit and reaps the leader. A controlled browser audit owns and closes
a separate Chromium instance. These limits require trusted programs. They
cannot contain a program that creates a separate session, limit file writes
or cap application memory. The native replay driver now emits individual
audit observations, changing its identity. Regenerate older exact native
saves with the current driver.

Run `python3 tools/cli/test_lifecycle.py` for the external crash, timeout,
stream corruption, output flood, cleanup and repaired-run exercise.

## Discover packages and contracts

```sh
cli=tools/cli/bloodsport
$cli api
$cli api --search bs_clock.advance --limit 1
$cli api --examples --package bs_clock
$cli api --package input --symbol input.decode
$cli api --package physics
$cli new ../queue --template observable
$cli api --workspace ../queue
$cli api --workspace ../queue --package bs_replay --symbol bs_replay.restore
$cli describe --project ../queue
$cli schema --project ../queue
$cli schema observation --project ../queue
$cli schema inputs --project ../queue
```

`api` uses Blood 0.0.25 in the selected trusted workspace. It locates
source modules using `blood map`, reads candidate package names from the
nearest package manifests, and checks names and paths via `blood pkg info`.
Inspect `deps`, `caps`, `source.path` and `allow_ffi` before adding a
dependency. The manifest gives platform-specific linker requirements.
Use `--package` for public signatures, source files and available doc comments.
Use the full symbol spelling reported by Blood with `--symbol`.
The inventory covers modules seen by the compiler. Empty packages or
external native libraries can be absent. A successful query does not
prove a target links. Run the target's build and exercise its entry point.

`describe --project` prints the local registration. `schema` lists available
JSON Schema documents. Pass a name to emit one Draft 2020-12 document on
stdout.

| Name | Value being described |
| --- | --- |
| `request` | V2 stdin request with JSON-encoded command strings |
| `play-assertions` | Extra exact or numeric checks for playable scenarios |
| `trace` | Entire recorded v2 replay including decoded stream values |
| `browser-inputs` | Generic array of explorer commands |
| `inputs` | App command array from the project's single-command `input_schema` or browser explorer registration |
| `observation` | One decoded row from a registered trace schema |
| `content` | Reload payload with the registered snapshot ID, field names, types and any numeric bounds |
| `inspector` | Registered live requests before session permissions and revision checks |

The last four depend on the project. Keep `input_schema` self-contained
and update it when changing the Blood decoder. Treat schema files as
structural checks. The application and runner still enforce constraints
such as a queue's total capacity, tick order, hash equality and per-tick
stream counts. JSON hash halves are unsigned 64-bit integers. Use a parser
that preserves them exactly. Run `python3 tools/cli/test_discovery.py`
with Python's optional `jsonschema` package for schema checks and discovery
against a separately extracted local SDK kit.

## Headless example runner

From the repository root with Python 3.10+, Blood 0.0.25 and Clang 16+ on PATH
(or set BLOOD_CC), run:

```sh
make -C tools/cli test
tools/cli/bloodsport run --example custom-world --record grid.json
tools/cli/bloodsport inspect grid.json --stream grid.cell --ticks 1:3
tools/cli/bloodsport replay grid.json
tools/cli/bloodsport run --example platformer --record jump.json
tools/cli/bloodsport inspect jump.json --stream player.height --ticks 7:10
```

## Independent programs

```sh
tools/cli/bloodsport describe
tools/cli/bloodsport new ../counter --template minimal
tools/cli/bloodsport test --project ../counter
tools/cli/bloodsport run --project ../counter
tools/cli/bloodsport new ../jobs --template observable
tools/cli/bloodsport describe --project ../jobs
tools/cli/bloodsport check --project ../jobs
tools/cli/bloodsport run --project ../jobs --live queue.pending --record jobs.json
tools/cli/bloodsport inspect jobs.json --list
tools/cli/bloodsport replay jobs.json --project ../jobs --from-tick 1
tools/cli/bloodsport bench --project ../jobs --repeat 10
```

Choose a new directory outside the repo. The templates copy independent Blood
sources, dependency manifests and relevant license files. They have no SDK
path references. Edit `app/main.blood` and run `blood check` or `blood test`
in the generated workspace. The minimal example depends only on a clock.
The observable example includes the typed replay and inspector packages.
The [decisions template](../../examples/custom-world/routing/README.md#audit-decisions-under-different-policies)
adds caller-defined scoring, an ordered audit and state restoration.
Copies are snapshots and do not track future SDK changes.

For a registered native scenario, `test --project DIR --scenario NAME`
accepts `--record NEW.json` and `--on-failure NEW_DIR`. Recording saves
the complete validated trace before checking assertions. Only an assertion
failure creates the failure directory. Open `timeline.html` locally or read
`checks.json`. Replay the trace to check determinism. To recheck the saved
assertions, build a trusted adapter with `build --project DIR --output BIN`
and run `play --adapter BIN/PROGRAM --suite NEW_DIR/case.json --scenario NAME`.
The saved case contains inputs, schema and expectations. Review it before
sharing.

Register an existing trusted Blood workspace by adding `bloodsport.json` at
its root. Use a non-built-in name starting with a letter, followed by letters,
digits, underscores or hyphens. The entry is the fully qualified Blood symbol.
For example, a plain program with no inspection hooks uses:

```json
{"name":"sandbox","entry":"sandbox.main","protocol":"native"}
```

To use the structured adapter protocol below, set `protocol` to
`bloodsport.headless.v2` and provide a default `inputs` array in the same
file. Override it with `--inputs FILE` at run or benchmark time. Registration
is per command. Only pass projects whose code you trust. Commands run with the
project as the working directory. Trace paths are relative to the CLI caller.
Offline inspection reads the saved trace and never builds the project.

`bench` builds the native entry once, warms it up, then measures 1–100 complete
processes including startup and standard IO, excluding compilation and output
validation. Programs should be deterministic and safe to repeat. The benchmark
rejects changing stdout and emits JSON with samples in nanoseconds, median,
host platform, Blood version, input and output hashes. These measurements do
not isolate the cost of a simulation tick. Use a real app profiler for that.

## Scalar examples (v1)

Record files must be new. Use `--inputs path.json` with `run` for a JSON array
of 1–100,000 integer commands, one per simulation tick. Defaults exercise
movement and a buffered jump. Both applications own initialization and stepping.

* **custom-world** uses a single wrapping 8×8 grid position. 0 waits, 1 moves
  right and 2 moves down. Synthetic 10/22 ms host frames feed a 16 ms fixed
  accumulator. The reported cell is y × 8 + x.
* **platformer** is a vertical jump simulation. 1 requests a jump and 0 waits.
  Each command drives one step. An application-owned body vector uses a
  generational ID and accepts jump requests for three ticks including the press.
  Its state hash covers height, biased velocity and request start/duration.

The Python program builds a temporary Blood workspace containing only the selected
packages, invokes the native entry and captures its stdout. Add examples explicitly
to APPS. Entries accept the JSON input array on stdin and emit a bs_replay.Checkpoint
and a bs_inspector.Sample as successive JSON lines per zero-based tick. Only
application-selected scalar streams are visible. The v1 trace stores example,
inputs and ticks with cumulative input hashes, post-update state hashes and samples.
Preserve unsigned 64-bit JSON integers when editing. Replay starts at initialization
and compares all ticks against the current binary. Hashes are diagnostic and provide
no authentication. The v1 examples have no snapshot restore. All examples are headless.

## Structured replay and restoration (v2)

```sh
tools/cli/bloodsport run --example dispatch --record queue.json
tools/cli/bloodsport inspect queue.json --list
tools/cli/bloodsport inspect queue.json --snapshot 0
tools/cli/bloodsport inspect queue.json --stream queue.released --ticks 1:3
tools/cli/bloodsport replay queue.json --from-tick 1
```

The [dispatch fixture](dispatch/main.blood) owns a pending deadline vector and
a logical clock. Each input schedules jobs relative to the current time, then
advances by an arbitrary interval (including zero), emitting all due deadlines in
insertion order. For example, use
`[{"advance":2,"delays":[5]},{"advance":3,"delays":[]}]` as the inputs file.
Delays and advances are unsigned integers up to 1,000,000. At most 256 jobs may
be queued including arrivals. The interval stream is logical time, not CPU time.

`--from-tick N` passes the post-update snapshot and input hash from tick N−1
and **only** the remaining commands to the adapter. It compares the restored
state hash before comparing the suffix checkpoints, snapshots and streams.
The prefix is trusted. Omit the option to verify the full recording from startup.
A v2 trace includes every serialized snapshot, so use short captures and exclude
private state. Replay depends on matching application schemas, deterministic
serialization and compatible backend settings.

### Register an application for one invocation

```sh
tools/cli/bloodsport run --example my-app --adapter ./my-program --inputs commands.json --record app.json
tools/cli/bloodsport replay app.json --adapter ./my-program --from-tick 1
```

Choose a non-built-in example name. The runner executes the explicitly selected
trusted program with your permissions, with no shell or arguments. The trace
cannot select an executable path. Offline inspection needs no program. Use
the [Blood request and snapshot types](../../extras/replay/snapshot.blood)
and [observation helpers](../inspector/observe.blood), or implement this wire format.

1. Read one JSON request on stdin. `start` is the zero-based tick, `previous` is
   a pair of unsigned 64-bit fields `lo` and `hi` (both zero at startup),
   `snapshot` is null or an object with string fields `schema` and `payload`
   (serialized JSON), and `commands` is an array of JSON strings, each encoding
   one application input. Commands use Python JSON with sorted keys, ASCII
   escaping, compact separators and finite numbers. Maximum request size is
   16 MiB and the recording may contain 1–100,000 commands.
2. Initialize or restore and validate the state, including schema and invariants.
   Write its hash as the first JSON line on stdout. Use diagnostics on stderr.
3. For each input write one JSON line with `checkpoint` (tick, input_hash,
   state_hash), `snapshot` and `streams`. Hash the full post-update state.
   Each stream entry has a name in `stream`, matching `tick`, `kind` and
   a JSON string in `payload`. Use `counter` for integers, `event` for any
   JSON data, or `span` for unsigned start/end pairs with end ≥ start.
   The recorded trace exposes decoded observation payloads under `value`.
   Snapshot payloads remain strings to preserve application serialization.

## Provenance and measurement

[Bloodshot frame_hash.blood](https://github.com/anomalyco/bloodshot/blob/9cd73ba4589f3d5d78c5d4eebfe2b875b3bdcc96/src/host/capture/frame_hash.blood)
(MIT, Anomaly, see extras/replay/LICENSE.bloodshot) has source SHA-256
`e5f4dc1623d2db67a27d6e9ad86f36eb7508d07968579891bccf05c60ea04545`.
The host module's full closure needs GPU buffers, stage and theme state. The
replay package extracts only WY_S0–3, FrameHash, wymix and wy_step (exported
as fold), with JSON derives and a fixed SDK seed. It consumes app-defined
word pairs. It does not reproduce the GPU buffer serialization.

Linux x86-64 AMD EPYC 9V74, Blood 0.0.25 default build, Debian Clang 19.1.7:
one 10,000-tick run took 8.334 ms and replay took 12.126 ms for native child
startup, input, simulation, serialization and pipe IO. Excludes compilation
and Python trace parsing/comparison. This is a smoke measurement, not a budget.

```sh
python3 -c 'import json; print(json.dumps([1,2,0,1]*2500))' > commands.json
tools/cli/bloodsport run --example custom-world --inputs commands.json --record large.json
tools/cli/bloodsport replay large.json
```

## Native draw capture and comparison

Use [draw's native setup](../../examples/draw/README.md) with WGPU_HOME exported
and Pillow (tested 13.0.0). Build after pulling changes to the capture program.

```sh
examples/draw/build.sh
tools/cli/bloodsport capture --output target/take1
tools/cli/bloodsport capture --output target/take2 --inputs target/take1/manifest.json
tools/cli/bloodsport compare target/take1 target/take2
python3 tools/cli/test_capture.py
```

Supply a new output directory. The optional input file accepts a manifest or
a JSON array of 1–256 integer pixel pairs such as `[[320,200],[160,200]]`.
Each pair drives a separate native Blood draw and blocking wgpu readback.
Expect up to 250 MiB of temporary raw data for 256 frames plus PNG storage.
The manifest preserves frame order, pointer coordinates, the SHA-256 of their
compact JSON array, adapter name and type, per-frame nanoseconds from before
the application draw through mapped readback, and SHA-256 of decoded pixels.
Timing includes CPU submission and waiting, excludes disk and PNG processing,
and does not measure display cadence or isolated GPU execution.

Each distinct 640×400 RGBA8 buffer gets one lossless PNG named by digest.
Recording decodes each PNG and checks it against the source bytes. Compare
requires matching inputs, verifies both sets of decoded hashes, ignores timing
and reports exact changed-pixel counts per differing frame (including alpha).
Differences or invalid captures exit nonzero. Different renderers may round
colors differently.

The [recorded pair](evidence/draw/manifest.json) used Linux x86-64, Blood
0.0.25, Clang 19.1.7, wgpu-native v29.0.1.1 and Mesa 25.0.7 llvmpipe **CPU
software rendering**. Replaying both inputs produced zero differing pixels
on that machine. No hardware GPU or presentation rate was measured.

## Live observations

```sh
tools/cli/bloodsport run --example dispatch --live queue.pending --record live.json
tools/cli/bloodsport inspect live.json --stream queue.pending
```

The runner validates each v2 tick as it arrives and immediately flushes matching
observations as JSON lines. Any registered v2 adapter can opt in by writing and
flushing observation rows during execution. Only the chosen stream is printed.
The optional recording still contains the full trace, including snapshots.
The runner buffers the trace in memory and saves it only after a successful
run. A failed run may already have emitted observations. Check the exit code.
This local read-only pipe has no network listener or mutation commands.

After the native draw setup above, run the combined example:

```sh
python3 tools/cli/combined.py --output target/queue-draw
```

The example consumes the four live pending-job counts, maps tick to horizontal
position and queue depth to height, then renders the collected positions as a
batch. It verifies the simulation replay, rerenders the manifest inputs and
compares decoded pixels. The output directory contains the simulation trace,
positions, and both capture directories. The reference software run produced
counts 2, 1, 2, 0 and four distinct frames with zero replay differences.

## Register a renderer

Use an explicit executable with `capture --renderer PATH --inputs FILE`.
The launcher runs this trusted program once for the whole sequence in a fresh
working directory. A manifest never selects an executable. The default remains
the native draw adapter. Both produce v2 manifests. Comparison still accepts
v1 draw captures. The CLI uses the renderer's reported dimensions and timing
description. It compares pixels and inputs independently of timing or renderer.

* Read one JSON object from stdin. The `format` is `bloodsport.capture.rgba8.v2`.
  The `inputs` array has 1–256 application-defined JSON values, one per frame.
  `inputs_sha256` hashes their compact, sorted-key, ASCII-escaped JSON.
* Write tightly packed top-to-bottom RGBA8 bytes to `0000.rgba`, `0001.rgba`
  and so on. Use fixed dimensions up to 8192 per side and 16,777,216 pixels.
  Reserve 4 × width × height bytes per frame plus PNG space.
* Emit a single JSON object on stdout echoing `format` and `inputs_sha256`,
  plus `size` as [width, height], nonempty strings `renderer`, `adapter_type`
  and `timing`, and `durations_ns` with one positive integer per frame.
  Send diagnostics to stderr. Return nonzero on failure.
* Use `--min-unique N` to fail publication when fewer than N distinct raw
  pixel hashes survive lossless PNG decoding. The default is one.
  Run `python3 tools/cli/test_renderer.py` for transport tests.

### Indexed mesh replay

Follow the [mesh prerequisites](../../examples/mesh/README.md) including
Playwright, Pillow and Chromium. The included adapter captures the composed
800×540 page with its labels and the real WebGPU mesh, using SwiftShader.
Timing covers pointer movement through two animation callbacks and screenshot.

```sh
examples/mesh/build.sh
tools/cli/bloodsport capture --renderer tools/cli/renderers/mesh --inputs tools/cli/renderers/orbit.json --min-unique 2 --output target/orbit
tools/cli/bloodsport capture --renderer tools/cli/renderers/mesh --inputs target/orbit/manifest.json --output target/repeat
tools/cli/bloodsport compare target/orbit target/repeat
```

On Linux Chromium 156.0.8078.79 with SwiftShader, the front, left and front
sequence produced two unique decoded images and three identical frame pairs
on replay. This measures software rendering. Browser fonts, compositor and
renderer versions can change pixel results.

[Record a terrain sequence](players/README.md#record-physics-and-rendered-frames-together)
with synchronized physics and debug frames. Check `sequence.json` for
decoded uniqueness and actual deadlines, then compare poses and contacts
with `manifolds --pose-atol 0 --atol 0`.

[Pipeline canvas readback](players/README.md#pipeline-terrain-canvas-readback)
with `record --pipeline 3` for supported players. Use `--require-cadence`
for a live timing gate or `--offline` for unpaced reproducibility checks.
`export-session` creates a metadata-only manifest by default.

See [MCP recording inspection](MCP.md) for optional read-only client access.

## Register observations and input scenarios

A new observable project declares a trace schema and a named scenario in
`bloodsport.json`. To exercise it outside the checkout:

```sh
tools/cli/bloodsport new ../suite --template observable
tools/cli/bloodsport describe --project ../suite
tools/cli/bloodsport test --project ../suite --scenario deadlines
tools/cli/bloodsport run --project ../suite --record suite.json
tools/cli/bloodsport inspect suite.json --schema
tools/cli/bloodsport bench --project ../suite --scenario deadlines --repeat 20
```

For existing v2 projects both fields are optional. Here is a fragment for a
program that emits a counter each tick and optional object events.

```json
{
  "trace_schema": {
    "id": "inventory.v1",
    "streams": {
      "items": {"kind":"counter","type":"integer","per_tick":true},
      "removed": {"kind":"event","type":"object"}
    }
  },
  "scenarios": {
    "take": {
      "inputs":[{"add":1},{"take":1}],
      "expect":[
        {"tick":0,"stream":"items","values":[1]},
        {"tick":1,"stream":"removed","values":[{"count":1}]}
      ]
    }
  }
}
```

With a schema the runner accepts only declared streams. It checks each tick
before live delivery and stores the schema in the recording for comparison
against the registration on project replay. A stream with `per_tick: true`
must appear exactly once per tick. Others may repeat or be absent. Counter
values are integers. Span values are objects with ordered start and end.
Events accept a declared top-level JSON type of integer, number, boolean,
string, array, object or null. The application owns nested field validation
and its separate snapshot schema. Change the schema ID when semantics change.

A named test builds the application and sends only the declared input commands.
Its assertions compare the ordered list of observation values at each selected
tick. Use an empty list for absence, or a nested list for one array event.
The scenario cannot mutate a snapshot. Omit `--scenario` for Blood unit tests.
For a benchmark, warm-up must satisfy every assertion and measured stdout must
match warm-up byte for byte. Reports include the verified scenario, tick and
assertion counts, final state hash, raw samples, median and nearest-rank p95
in nanoseconds. The binary digest identifies the local build. Use identical
inputs, toolchains and host conditions for comparisons.

See [backend comparison and report aggregation](PARITY.md) for native/browser sampling, tolerance rules and rig captures.

## Drive playable scenarios

Use [live recording](players/README.md#record-live-actions) to drive a trusted
player one input at a time with `bloodsport record`. Inspect each sample and
screenshot before deciding the next input, then reuse the exported suite with
`play`. Run `describe` for registered interactive players.

[Replay Launch across SDL and Chromium](players/README.md#replay-a-native-recording-in-a-browser)
with a shared suite. Use `inspect TRACE --timeline` for an action log or
`inspect TRACE --breakpoint '{"stream":"scene.position","values":["air"]}'`
to locate the first airborne snapshot. The same predicate can end a
`record` session at that checkpoint.

See the [player guide](players/README.md) for private Linux window input,
browser screenshots, HTML failure timelines and additional app assertions.

`play` launches only the adapter named on the command line. The suite contains
a name, a trace schema, application commands and assertions in the same format
as an observable project. No executable path is read from the suite. The
runner passes commands to the adapter and evaluates expectations separately. Use a trusted adapter and review the chosen inputs.

Build the [Launch](../../examples/interactive-platform/README.md) and
[Relay](../../examples/relay/README.md) web applications first. These fixtures
require Python Playwright and Pillow and launch local headless Chromium at
`/usr/bin/chromium` with SwiftShader. They do not require a shared desktop.

```sh
examples/interactive-platform/build.sh
examples/relay/build.sh
cli=tools/cli/bloodsport
players=tools/cli/players
"$cli" play --adapter "$players/launch" --suite "$players/launch.json" \
  --scenario jump --record target/jump.json --on-failure target/jump-failure
"$cli" play --adapter "$players/relay" --suite "$players/relay.json" \
  --scenario delivery --record target/delivery.json --on-failure target/delivery-failure
"$cli" inspect target/delivery.json --stream mission.status
"$cli" replay target/delivery.json --adapter "$players/relay"
python3 tools/cli/test_play.py
```

Each tick here is one command and observation, independent of physics tick
rate. Launch uses Space, focus loss, Tab, a touch tap and Stop. It reads the
page tick counter and classifies the triangle's vertical position from
actual canvas pixels. Relay uses Space and the resume, jump and reset
buttons. It reads the application's status, jumps and tick attributes to
check pausing, waiting at the crossing, delivery and reset. Neither adapter
writes world state. The snapshots describe those visible observations only.
Replay starts at the beginning and compares the resulting semantic events,
without requiring identical browser frame timing.

Choose fresh paths. `--record` saves a complete schema-validated trace even
if a subsequent assertion fails. `--on-failure DIR` writes a bundle only
when a complete valid trace fails an assertion. Initialization, transport
and schema errors do not produce replayable traces. A bundle contains the
selected case, trace and failure summary including the adapter file digest.
It may contain sensitive recorded data. Inspect before sharing.

```sh
"$cli" inspect target/jump-failure/trace.json --stream scene.position
"$cli" replay target/jump-failure/trace.json --adapter "$players/launch"
"$cli" play --adapter "$players/launch" --suite target/jump-failure/case.json --scenario jump
```

Replay checks reproducibility, so it can succeed for a reproducible bug.
The last command reruns the original assertions. The browser test omits
the initial key press to prove that the runner catches a grounded triangle
when a jump was expected. Offline CLI inspection and the optional MCP
server never invoke a player.

## Portable application starters

For an independent physics project follow the [source-kit setup](walkthrough/PHYSICS.md).
It exports both targets using the installed project's own build script.
The commands below use the checkout-based layout.

Use Python 3.10+, Blood 0.0.25, Clang and wasm-ld (tested with LLVM 19).
For physics also install Cargo, Rust and the wasm32-unknown-unknown standard
library, e.g. with `rustup target add wasm32-unknown-unknown`. Cargo needs
registry access on first use unless the locked crates are cached.

```sh
cli=tools/cli/bloodsport
$cli new ../pointer --template graphics
$cli new ../launch --template physics
$cli doctor --project ../launch
$cli check --project ../launch
$cli test --project ../launch
$cli build --project ../launch --output ../site
$cli build --project ../launch --target native --output ../host-lib
$cli run --project ../launch
```

Substitute `../pointer` for the graphics-only version. Open the printed
loopback URL in a WebGPU browser and move the pointer or press Space in
the physics scene. Ctrl-C stops the server. Set `--port 8080` to pin the
port. Only the built site is served. Everything under `web/` is public.
`doctor` reports tool probes as JSON and exits nonzero for missing tools.
It cannot predict linker compatibility, crate availability or GPU support.
`test` runs native Blood tests and builds the Linux library. The optional
`python3 tools/cli/test_portable.py` additionally needs Pillow, Playwright
and Chromium (`CHROMIUM` overrides /usr/bin/chromium). It generates both
apps outside the checkout and checks actual canvas pixels with SwiftShader.

Web exports include the Bloodshot MIT shader, source revision and notices.
The physics project ships the locked Rapier 0.22.0 bridge, its source
audit and dependency metadata. Review third-party license obligations
before redistribution. Native exports are Linux shared libraries and C
headers for your host. Plain and observable projects export an executable
instead. Output directories must be new.

### Register your own host capability

A trusted workspace can register this host in `bloodsport.json`:

```json
{"name":"pointer","protocol":"webgpu.v1","entry":"draw","module":"draw","solver":false}
```

`entry` selects the Blood package. `module` names the WASM file or Linux
library and header. Keep your page in `web/index.html`. To add a pointer
pressure capability, read `PointerEvent.pressure` in your host, clamp it to
0..1, and pass the value as an extra f32 argument of the app's exported
`draw_frame` in `app/lib.blood`. Update the JS call and rebuild the native
header for C callers. Keep the browser event object and buffer lifetime in
the host. Blood receives the value and decides its effect on drawing.
No CLI registration executes shell commands.

The physics starter uses `solver:true`. Its host instantiates `solver.wasm`
first and passes the exports as `env` to `scene.wasm`. The application
explicitly grants `physics.Solver` inside `app/scene.blood`, owns IDs and
steps, and closes the world. Extend the locked bridge under `solver/src`
and matching declarations in `packages/physics` together. Keep package
dependencies and exported symbols in sync in `app/package.blood` (web)
and `app/package.native` (Linux). The latter omits WASM linker flags.

## Reload tuning and content between commands

```sh
cli=tools/cli/bloodsport
$cli new ../tasks --template observable
$cli session --project ../tasks --content ../tasks/content.json --record accepted.json
```

Enter `{"delays":[3]}` and wait for the accepted tick. In another terminal
edit `fields.advance` from 1 to 2 in the content file. Enter `{"delays":[]}`.
The second interval now releases the job at time 3. Send EOF to save the
recording. Verify it after further edits with
`tools/cli/bloodsport replay accepted.json --project ../tasks --from-tick 1`.

A v2 application with a trace schema opts in via this project member:

```json
{"reload":{"schema":"queue.content.v1","snapshot":"dispatch.v1","fields":{"advance":"integer"}}}
```

The content file carries the same schema and snapshot IDs and actual values
in `fields`. Registered types use the stream type vocabulary. Use arrays or
objects for structured content. Write changes via atomic file replacement.
The CLI samples the file (up to 64 KiB) before each command. Content fields
and command fields must be disjoint. Blood receives the merged command,
validates domain constraints, and decides how the update affects its state.
Each line uses a fresh process of the same build, restoring the previous
snapshot and verifying its state hash. The CLI checks the returned snapshot
ID before committing that tick. On rejection the next line can retry from
the last accepted state. There is no automatic schema migration or code
reload. Use this for snapshot-contained state because process side effects
cannot be rolled back. Only accepted effective inputs are saved. A session
with any rejection or zero accepted lines exits nonzero at EOF.

## Bounded scenario fuzzing

```sh
tools/cli/bloodsport fuzz --project ../tasks --seed 12 --cases 8 --steps 32 \
    --timeout-ms 2000 --on-failure ../failure
```

Register a nonempty `fuzz.corpus` array of complete commands. The generated
observable project also supplies `fuzz.progress`, e.g.
`{"stream":"queue.interval","window":4}`. This opt-in rule flags four
consecutive transitions with no change in the chosen per-tick value.
Select a signal that should progress under *every* corpus sequence. Idle
state can be intentional. Omit the rule to skip this heuristic. For
a negative example, replace the queue corpus with
`[{"advance":0,"delays":[]}]` to detect a stall at tick 4.

Each case starts fresh. The high 64 bits of SHA-256 over ASCII
`bloodsport.v1/SEED/CASE/STEP` modulo the corpus length select an input
(zero-based indices). Limits are an unsigned 64-bit seed, 128 cases,
512 steps each and 1–10000 ms per native process after compilation.
The corpus is limited to 4096 commands and 1 MiB. Each possible batch
must fit the v2 request size. Runs stop at the first signal, nonzero
exit, timeout, malformed trace or progress failure. Reports include a
binary hash and digest of the request sequence through the last case.
Timing can vary with machine load. Run only trusted single-process apps.
A timeout or more than 64 MiB of output stops the program and its
descendants. These limits do not sandbox filesystem or memory access.

A new failure directory receives `report.json`, exact `inputs.json`
and, when available, a valid `trace.json` for replay. Reproduce a hang
with the same bounded fuzz invocation, omitting the existing output
directory. To inspect a stall, use `inspect ../failure/trace.json --list`
or `replay ../failure/trace.json --project ../tasks`. These execution
commands are local CLI operations. The read-only MCP server only reads
recordings explicitly registered by its operator.

## Reload and explore a running browser project

New graphics and physics projects include `web/controls.js`, a local host
registration called from `web/index.html`. Run the project and edit
`web/content.json`. Set `fields.scale` to a number from 0.25 through 1.25
and press **R** in the page. The loopback server rereads only this public
content file (64 KiB maximum). Rebuild to change code. A static web export
fetches its own content URL. Changes take effect on R, including the first
load of a customized value. Reload attempts are serialized.

The host checks the content and snapshot IDs before replacing state. Graphics
copies the current pointer. Physics saves and restores a Rapier checkpoint
(version 0x00160001), rebinds the moving body and compares position and
linear velocity before closing the old world. Input state and accumulated
time stay in the host. A rejected edit keeps the old state and scale.
Inspect the canvas attributes `data-content` (successful generation) and
`data-rejected` (last error). Scale affects presentation only. Checkpoints
are local to this solver instance. They cannot migrate to another build.

```sh
cli=tools/cli/bloodsport
$cli describe --project ../launch
$cli explore --project ../launch --seed 8 --steps 16 --cases 2 --on-failure ../failure
# If a case fails, reproduce the saved reduction
$cli explore --project ../launch --inputs ../failure/reduced.json --shrink 0
```

Use trusted local workspaces with Playwright and Chromium. The explorer
requests SwiftShader and reports the observed adapter. It serves the built
site on loopback and opens `/?controlled=1` at 640×400. The starter routes
actual browser input through its existing listeners and calls the same
frame function with explicit step counts. External gamepads or manual
interactions may perturb input. Each passing sequence runs twice on fresh
pages. It compares observations exactly and reports build file digests,
browser, renderer and input and output hashes. The checks cover the submitted
geometry and app state. The separate `test_portable.py` also checks canvas pixels.

For a custom host, register `explorer.protocol` as `bloodsport.browser.1`
in `bloodsport.json`. Provide a `corpus`, inclusive numeric `ranges` keyed by
observation, and `frame` and `tick` field names. On controlled pages expose
`window.bloodsport.renderer` and `step(command)` returning a JSON observation
map. Frame must advance by one and tick by `steps` from zero. Commands supply
1–8 steps and optionally `move:[x,y]`, `click:true`, `key:"Space"`,
`content` or app-defined `input`. Graphics uses one step per draw.
The generated ranges check center position, positive radius and agreement
with pointer or solver coordinates. Adapt the ranges to your own application.

The explorer uses the same seed generator as native fuzzing. Choose up to
16 cases of 128 commands, or pass an explicit command array (up to 128
commands, 64 KiB). A page trial has a 20-second execution timeout after
page creation. Browser startup, teardown and compilation are separate.
The first failure writes `report.json`, `inputs.json`, `trace.json`,
`reduced.json` and `reduced-trace.json` under a new `--on-failure` directory.
For range and progress failures, `--shrink` allows 0–12 chunk deletions
(default 4 attempts) preserving the failure kind and stream. The result
may have further reductions. Other failures retain the original sequence.
These reports belong to the browser explorer and are separate from
v2 replay files and the read-only MCP interface.

## Reproduce a browser assertion on Linux

`reproduce` rebuilds a trusted local project as a Linux shared library,
drives the reduced browser commands in an isolated process, then runs
the same registered progress and range checks. It compares observations
up to and including the failure. Exit zero means **the failure reproduced**.
A native pass, another assertion, differing observations, malformed output,
a crash or a 20-second driver timeout returns nonzero. The command uses
recorded browser evidence and needs no local browser to replay it.

From the checkout root, reproduce the [intentional pointer failure](evidence/reproduce/graphics/report.json):

```sh
cli=tools/cli/bloodsport
tmp=$(mktemp -d)
$cli new "$tmp/app" --template graphics
python3 - "$tmp/app/bloodsport.json" <<'PY'
import json, pathlib, sys
path = pathlib.Path(sys.argv[1])
data = json.loads(path.read_text())
data["explorer"]["ranges"]["x"] = [0, 400]
path.write_text(json.dumps(data))
PY
$cli reproduce --project "$tmp/app" --bundle tools/cli/evidence/reproduce/graphics \
    --output "$tmp/native.json"
```

The browser reached x=500. The explorer reduced four commands to one.
The [physics fixture](evidence/reproduce/physics/native.json) deliberately
requires radius 12–200. It preserves the entire launch sequence with
`--shrink 0` so replay must cross a mid-flight checkpoint and scale change.
Run `python3 tools/cli/test_reproduce.py` for both fixtures plus a modified
native implementation and a tampered input test. Generate a fresh bundle
with `explore --on-failure DIR`. Use only new assertion bundles with surface
dimensions and reduction digests. The digests detect accidental edits and
cannot authenticate a bundle.

The starter drivers compare submitted geometry and simulation state.
They do not present native pixels or replay wall-clock browser scheduling.
Every field must match exactly by default. With `--atol 0.005`, only
top-level numeric fields listed in `explorer.coordinates` and registered in
`ranges` may differ by up to 0.005 pixels (hard maximum 0.01). Frame, tick
and the failing stream and index remain exact. The report includes both
traces, driver and build digests, renderer and first difference.

Independent hosts can supply a trusted executable explicitly with
`--adapter PATH`. The CLI never chooses an executable path from the
bundle or project. Register the same observation contract for both
backends. Each browser observation supplies integer `width` and `height`
in 1–16384. The driver receives a JSON object on stdin with `abi`
(the application's `explorer.native` ID), `library` (absolute path to the
fresh build), `commands` and `surfaces` (ordered width and height pairs).
Write one JSON array of observation maps to stdout, one per command.
Keep diagnostics on stderr. Build and run only trusted local code.

## Local live inspection

For historical component views and replayable tuning on native and browser
hosts, see [public object recording](object_example/README.md).
Compare named settings with a [seeded preset sweep](object_example/README.md#sweep-registered-presets) using `record --sweep`. Use [compare --sweeps](object_example/README.md#compare-two-recorded-builds) to verify saved results across builds.
Locate the [first changed public observation](object_example/README.md#find-the-first-public-difference) with a registered timeline.
[Reduce and repeat a paired divergence](object_example/README.md#reduce-a-paired-divergence) with `reduce --sweeps`.
[Inspect selected reduced frames](object_example/README.md#inspect-reduced-frame-differences) with `--pixels`.
[Diagnose a render-only change](object_example/README.md#diagnose-a-render-only-change) with matching observations and renderer identity.
[Shorten a render-only reproduction](object_example/README.md#shorten-a-render-only-reproduction) with an explicit deletion budget.
[Group visual signatures across seeds](object_example/README.md#group-render-only-failures-across-seeds) with `--batch-limit`.
[Reduce group representatives](object_example/README.md#reduce-one-representative-per-group) with a shared `--group-budget`.

Run a trusted, newly generated graphics or physics application in a fresh
headless Chromium instance through Playwright. Use the same Chromium and
SwiftShader setup as `explore`. The inspector uses a private stdio channel.
It opens no HTTP listener, allows no user-supplied script or executable,
and serves browser GETs from the temporary site via request interception.
It runs your application code and build tools, so use a trusted workspace.

```sh
cli=tools/cli/bloodsport
tmp=$(mktemp -d)
$cli new "$tmp/app" --template graphics
$cli schema inspector --project "$tmp/app"
echo '{"op":"get"}' | $cli live --project "$tmp/app"
$cli live --project "$tmp/app" --allow-tuning --allow-reload <<'JSON'
{"op":"get"}
{"op":"set","revision":0,"fields":{"scale":0.5}}
{"op":"reload","revision":1}
JSON
```

The first response advertises enabled operations, numeric bounds, state
and schemas. Send one JSON object per line, at most 64 KiB. The application
keeps running between requests. Use the latest `state.revision` to edit.
A successful set changes only in-memory state. Reload reads the one fixed
file `web/content.json` and requires matching content and snapshot IDs.
No paths are accepted in requests. Both operations wait for an observation
of the new revision. The starter's radius changes from 144 to 72 pixels
and returns to 144 after reload. The host disables the R shortcut during
inspection. EOF ends the session. Any rejected request results in a nonzero
exit at EOF, even if later requests succeed. A disconnect may leave an
unconfirmed edit. Inspect a fresh session before continuing.

To register a custom host, add both of these members to `bloodsport.json`
and implement the matching operations in your own web entry point.

```json
{
  "reload": {
    "schema": "triangle.content.1",
    "snapshot": "pointer.1",
    "fields": {"scale":"number"},
    "bounds": {"scale":[0.25,1.25]}
  },
  "inspector": {
    "protocol": "bloodsport.inspector.1",
    "observations": ["frame","radius","x","y"],
    "tunables": ["scale"],
    "reload": true
  }
}
```

Register up to 64 numeric observations and 64 tunables. Tunables must
exactly match the registered content fields and bounds. Choose `number`
or `integer`. Set `inspector.reload` to false to prohibit file reloads.
Session flags cannot expand the app's registration.

Only when `window.__bloodsportLocalInspector` is present, expose
`window.bloodsportInspector.read()`. Return null while waiting for a
completed frame, then return `{schema,snapshot,revision,fields,observations}`.
Project only public numeric observations. If the host opts into writing
and the marker's `write` flag is true, also implement
`commit(revision, data)`. Verify revision, schema IDs, fields and restored
state before swapping. Return false on rejection. On success increment
revision exactly once, return true, and defer `read()` until the new state
has been rendered. See the generated `web/controls.js` for an example.
The marker controls local host behavior and is not an authentication
mechanism. Keep secrets out of browser code and observations.

Run `python3 tools/cli/test_live.py` for the external project proofs.
The [recording MCP server](MCP.md) has no live command or tunable access.

## Capture the exact failing frame

Use the graphics or physics starters, Pillow, Chromium/Playwright and
Linux x86-64 with Clang 19. Build the pinned bgpu v0.1.4
prefix using `scripts/bgpu.sh` or set `WGPU_HOME`.
After preparing the pointer fixture from the preceding section, run

```sh
$cli explore --project "$tmp/app" --inputs tools/cli/evidence/reproduce/graphics/inputs.json \
  --profile-frames 4 --capture-failure --on-failure "$tmp/case"
# The assertion above intentionally exits 1. Its native reproduction should return 0 here.
$cli reproduce --project "$tmp/app" --bundle "$tmp/case" --output "$tmp/comparison.json" \
  --pixels "$tmp/pixels"
```

The optional profile samples up to 128 frames total across the first
attempt of each case. Input dispatch, host step round trip and observation
validation use monotonic host nanoseconds. Retries and reductions stay out of
the samples. These are synchronous durations that include automation overhead.

Capture repeats only the reduced range or progress failure. It reads one
WebGPU canvas synchronously with the final step and verifies all observations
against the reduction before accepting the PNG. Inspect `capture_error`
if replay changes or the canvas is empty. Surfaces must be at most 2048×2048
with width divisible by 64 for native row alignment. The built-in Linux
driver preserves the exact 64-byte draw record from that command, including
content scale. The native runner uses the existing wgpu triangle pass and
Bloodshot shader on an offscreen RGBA8 attachment. It does not capture a
desktop compositor or use an external adapter.

By default `--pixels` additionally requires identical decoded RGBA8 bytes for success.
No mask, numeric coordinate tolerance or edge allowance changes this check.
Inspect `browser.png`, `native.png`, `diff.png` and `manifest.json` in the new
diagnostic directory. Red marks interior changes, orange marks shared edges.
The manifest includes build hashes, adapters, command index, application
tick and timing scopes. Browser step and blocking PNG readback use browser
milliseconds. Native encoder setup and blocking submission/readback use
monotonic host nanoseconds. These are individual samples and imply no FPS.

Recorded on Chromium SwiftShader and native CPU llvmpipe:

| Evidence | Tick | Draw records | Strict RGBA result |
| --- | ---: | --- | --- |
| [Pointer](evidence/pixels/graphics/manifest.json) | 1 | Identical | All 256000 pixels match |
| [Launch](evidence/pixels/physics/manifest.json) | 77 | Identical | [22 changed pixels](evidence/pixels/physics/diff.png) out of 126720, maximum channel delta 1 |

The launch mismatch returns nonzero even though the same application
assertion fired. Reproduce either saved frame using the corresponding
`evidence/pixels/NAME` as the bundle with the registered ranges from
`test_reproduce.py`. Run `python3 tools/cli/test_failure_pixels.py` to check
reduction, the bounded profile, deliberate color drift and PNG tampering.

## Isolate a project build

```sh
cli=tools/cli/bloodsport
tmp=$(mktemp -d)
$cli new "$tmp/app" --template observable
$cli test --project "$tmp/app" --isolated --scenario deadlines
$cli run --project "$tmp/app" --isolated --record "$tmp/trace.json"
$cli replay --project "$tmp/app" --isolated "$tmp/trace.json"
```

`--isolated` copies the project registration and only its declared
`isolated_sources` to a temporary directory. New projects list their
initial sources. Add newly required paths explicitly, including publicly
served web files. Use regular relative files under the project, including
`workspace.blood`. Hidden paths, symlinks, traversal, more than 4096 files
and projects above 128 MiB are rejected. The CLI stages checks, tests,
runs, builds, replay, benchmarks, fuzz, exploration and reproduction this
way on request. Cargo builds into a fresh target directory. Relative command
arguments like `--record` still refer to the caller's directory.
The staging directory is removed when the command exits. To change web
content from the original folder while running, use a regular project run.

Use this to detect undeclared dependencies in a trusted application. Processes
still have local permissions, environment variables, tools, compiler caches
and any network access granted to the caller. This option provides no security
sandbox for untrusted code.

## Export a standalone native reproduction

```sh
cli=tools/cli/bloodsport
tmp=$(mktemp -d)
$cli export-repro --template graphics --bundle tools/cli/evidence/pixels/graphics \
  --output "$tmp/case.zip"
unzip -q "$tmp/case.zip" -d "$tmp/extracted"
(cd "$tmp/extracted" && python3 -I run.py result.json)
```

The exporter takes a reduced assertion directory, never a project tree.
It regenerates a clean graphics or physics application from public
[revision 16c04f9](https://github.com/kcc989/bloodsport/commit/16c04f98d551095fa9af5cfc69864a1cd1570388)
using Git objects already in the checkout. A shallow clone must contain
that revision. A separate native build must reproduce the same observations
and assertion before the CLI writes a ZIP. The extracted runner verifies
SHA-256 digests and stages only its declared files for another fresh build.
It requires no Bloodsport checkout, browser or GPU on the receiving machine.
Use Linux x86-64, Python 3.10+, Blood 0.0.25 and Clang. Physics also needs
Cargo and the locked dependency cache or registry access. Set
`CARGO_NET_OFFLINE=true` to enforce a cache-only build.

The archive includes reference sources, a Python runner, notices, reduced
pointer and keyboard commands, numeric scale edits, assertion bounds and
numeric starter observations. It drops project names, raw app code, private
snapshots, paths from the case, driver descriptions, screenshots, profile
data, environment variables and logs. Custom `input` payloads and unsupported
content are rejected. A case needing custom app behavior may fail validation.
Review the remaining inputs and numbers for sensitive information before
sharing. The kit reproduces the native assertion, not the visual comparison.
Treat source archives as executable code. Digests detect changes but cannot
authenticate an untrusted archive. Local evaluation only, subject to the
[SDK licensing notes](../../docs/SDK.md).

`python3 tools/cli/test_repro_kit.py` checks isolated workflows, extraction,
repeatable ZIP bytes, digest failures, redaction canaries and unsafe inputs.

### Raster comparison modes

`reproduce --pixels DIR` defaults to `--raster-mode exact`. The optional
`--raster-mode bounded` accepts a difference only with identical submitted
record hashes, unchanged alpha, RGB deltas of at most one level, and at
most one changed pixel per 4000 surface pixels (rounded down globally).
All other assertion and observation checks still apply. The CLI retains
strict `pixel_match` and reports `raster_accepted` separately. The rendered
diff and measurements always show every changed pixel.

At launch tick 77, replaying the same record using native wgpu with
[SwiftShader](evidence/pixels/physics/swift.json) matched Chromium
SwiftShader byte for byte. Switching only the native Vulkan implementation
to [llvmpipe](evidence/pixels/physics/llvm.json) yielded 22 changes in
126720 pixels. Eleven occurred away from contrast edges. Both accepted
the explicit bounded mode (budget 31). Only SwiftShader passed exact mode.
The driver choice affected this result. This experiment does not isolate
which interpolation or conversion stage rounded differently or establish
a hardware tolerance. To repeat on Linux set `VK_DRIVER_FILES` to the
chosen Vulkan ICD manifest before each native replay. Chromium's bundled
SwiftShader may need `BS_ALLOW_NONCOMPLIANT=1` for this test.

## Draft a scenario from a trusted recording

`scenario` reads an application-registered v2 trace without running any
code from it. It writes a new JSON suite for `play`. Choose a known-good
recording and review the draft before adopting its checks.

```sh
cli="$PWD/tools/cli/bloodsport"
proof=$(mktemp -d)
"$cli" new "$proof/app" --template decisions
"$cli" test --project "$proof/app" --scenario weights --record "$proof/run.json"
"$cli" scenario "$proof/run.json" --name priority --through 1 \
  --stream routing.choice --stream routing.eligible --output "$proof/priority.json"
"$cli" build --project "$proof/app" --output "$proof/bin"
"$cli" play --adapter "$proof/bin/station-router" --suite "$proof/priority.json" --scenario priority
```

The draft retains all commands from input zero through the specified
inclusive index, or the full sequence if omitted. This preserves setup and
keeps the original tick numbers. Each selected stream creates an exact
ordered `values` assertion at every retained input, including an empty list
when no event occurred. Select up to 100,000 assertions. Replace an exact
numeric list with `within` only when the allowed range is justified.

The suite includes the structural stream contract and excludes snapshots,
build metadata and values from unselected streams. Commands and selected
values can still be sensitive. The source digest identifies the file used
to draft the case. The CLI checks the selected prefix against the stream
schema but cannot establish that the recording itself is correct.

Native `bench` reports stdin and stdout byte counts. For an observable
project, `workload` includes input count, total observations and samples per
stream. Counter entries include minimum, maximum and last value. These
describe one validated warmup, and every timed process must emit identical
bytes. The measured interval includes startup and stdio. It excludes
compilation and aggregation. Use `summarize` to group matching reports.

## Reduce a native assertion failure

Start with a failure folder produced by `test --scenario --on-failure`
or `play --on-failure`. Use the same trusted, standalone native executable.
The CLI never selects executable paths from a recording.

```sh
cli=tools/cli/bloodsport
"$cli" reduce --bundle failed --adapter bin/station-router \
  --output reduced --attempts 24 --timeout-ms 2000
"$cli" replay reduced/trace.json --adapter bin/station-router
"$cli" play --suite reduced/case.json --adapter bin/station-router --scenario weights
```

Here the last command should reproduce the original failed expectation.
Use the saved scenario name for other applications. The reducer verifies
the adapter digest, re-executes the full case and compares the original
trace and checks before searching. It pins the earliest failed command
and deletes entire other commands. Every retained input, including its
policy, stays unchanged. Assertions on deleted inputs are dropped.
Other assertions are reindexed and must retain their pass/fail status.
All observations at the pinned input and all retained failing values
must agree, apart from tick indices. Build provenance must stay unchanged.

The result includes the case, trace, checks, timeline and `reduction.json`.
The latter maps reduced inputs to their original indices, records trials,
and identifies source and result files by SHA-256. A successful reduction
means the failure repeated twice on the final inputs. It may retain the
entire case. It does not prove global minimality or causal equivalence.

Limits are 256 commands, 4096 checks, 32 MiB per source JSON and trial
response, 1–64 deletion trials and 1–10000 ms per child process. Budget
for one original and two final runs in addition to the trials. Timeout,
malformed output or a failed process aborts without publishing a result.
Use a fresh output folder and a stateless native adapter that exits after
each request. Avoid launching browser servers or interactive sessions here.
