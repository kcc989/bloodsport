# Find the first changed observation across Blood builds

Try the [jump regression exercise](walkthrough/JUMP.md) for a scripted
source-kit edit, cross-host replay and verified repair.

Use `diagnose` when two trusted native projects can consume the same JSON
commands and expose some of the same typed observations. Each project owns
its state, event order, schedule and checkpoint layout. Both builds run
locally. No browser, graphics driver, server or Python package is required.

## Try it with a queue migration

Start in a checkout with Blood 0.0.25 and its native toolchain on PATH
([setup](../../docs/SDK.md)). Use Python 3.10 or newer.

```sh
cli="$PWD/tools/cli/bloodsport"
work=$(mktemp -d)
python3 tools/cli/debug_queue.py "$work/Queue"
cd "$work/Queue"
```

The exercise creates independent workspaces from the observable starter and
keeps the original, a faulty port and the repair. The new snapshot format
renames the list of pending deadlines. A separate change accidentally reports
the current clock time for every released job. The pending counts still
agree. Even the faulty port and the repair save identical snapshots.

Open `failure/timeline.html` locally. At input 2 the clock advances from 3 to
7. The original emits deadlines `[6,4]` in submission order. The faulty port
emits `[7,7]`. The first difference has path `[0,0]`, the first observation
in that stream and its first array element. Both builds independently
restore their checkpoint after input 1 and reproduce the final two inputs.
Compare `count-only/report.json` and `success/report.json` to see how the
scope of a passing comparison depends on the streams selected.

## Run the public commands

```sh
"$cli" describe
"$cli" describe --project original
"$cli" schema inputs --project original
"$cli" schema observation --project regression
"$cli" diagnose original regression --inputs drive.json \
  --select queue.pending --select queue.released --output investigation
```

The last command exits 1 for this regression. Read the JSON summary on
stdout. An operational error also exits nonzero and reports a diagnostic on
stderr. Require a complete report before interpreting a difference.

```sh
"$cli" inspect investigation/candidate.json --timeline --ticks 1:3 --select queue.released
"$cli" inspect investigation/baseline.json --snapshot 1
"$cli" replay investigation/baseline.json --project original --isolated --from-tick 2
"$cli" replay investigation/candidate.json --project regression --isolated --from-tick 2
"$cli" diagnose original repaired --inputs investigation/inputs.json \
  --select queue.pending --select queue.released --select queue.interval --output verified
```

Expect exit 0 on the last command. The CLI verifies the full suffix within
each build, including state hashes, snapshots and all streams. A difference
at tick 0 requires a fresh run. On a match, it checks from the midpoint.
A failed restore or a changed suffix prevents publication of a verdict.

## Integrate another application

- Read `describe` → `diagnose` for protocol, backend and input limit.
  Both projects need a v2 registration, `trace_schema` and
  `isolated_sources`. Staging copies registered sources and the manifest.
  It provides build separation only. Run trusted applications.
- Provide a JSON array of 1–4096 inputs within both applications' limits.
  The same canonical commands go to both builds. Their rolling input hashes
  must agree. The applications parse and validate their own commands.
- Repeat `--select` for 1–32 distinct names. Check that each stream has
  the same meaning and units across versions. Selected declarations must
  agree. Other registrations and snapshot schemas may differ. An optional
  stream with no observations on either side cannot establish a match.
- Comparison is exact and type-sensitive, including nested values and
  repeated events in each stream. The order between different streams is
  ignored. Ties use selection order. An equal result covers only the
  selected behavior for these inputs. Use [sample and diff](PARITY.md)
  for backend reports with explicit floating-point tolerance.
- Use a fresh output directory. `report.json` identifies the Blood and
  configured C driver versions and executable SHA-256 hashes, native
  development mode, host OS and architecture, staged source hashes, binary
  hashes, input file digest, trace digests and verified checkpoint ranges.
  This does not inventory all shared libraries. The report references
  source builds. Keep your original workspaces to rebuild them.
- `observations.json` contains full selected values and per-stream changes.
  The script-free HTML abbreviates long values. The two replay traces
  contain full inputs, observations, opaque application state and any
  application-provided provenance. Review them before sharing. Diagnosis
  executes applications through the local CLI and adds no MCP mutation.

## Compare a browser host with Linux

For exact disk saves tied to a single physics build, see [Rewind](REWIND.md).


For an end-to-end task from the checkout, run

```sh
cli="$PWD/tools/cli/bloodsport"
work=$(mktemp -d)
python3 tools/cli/debug_hosts.py "$work/Radii"
cd "$work/Radii"
```

This opt-in exercise needs Linux, Blood 0.0.25, LLVM 19 with wasm-ld,
Playwright, Chromium (`CHROMIUM` or /usr/bin/chromium), Pillow and
[wgpu-native v29.0.1.1](../../examples/draw/README.md) in `WGPU_HOME`.
It creates independent graphics projects, changes the radius rule only
when x exceeds 400, verifies the first mismatch at input 2, reads the
native radius through `inspect`, and applies and checks the repair. It
also verifies that a small change fails exact comparison but passes an
explicit 0.005 pixel radius allowance. Inspect `failure/timeline.html` and
`repaired/timeline.html`. The script checks all manifest file digests.

For your own trusted projects use `describe` → `diagnose.hosts` and
`describe --project DIR` → `diagnosis` to find compatible registrations.
The first project supplies the browser build. The second supplies the
Linux library. Pass the same directory twice to check a single revision.

```sh
"$cli" diagnose baseline regression --inputs commands.json \
  --select frame --select x --select radius --tolerance radius=0.005 \
  --pixels --output rerun
"$cli" inspect rerun/candidate.json --stream radius --ticks 2:2
"$cli" diagnose baseline fixed --inputs rerun/inputs.json \
  --select frame --select x --select radius --pixels --output verified
```

The first command should exit 1. The repaired run should exit 0.
The command accepts 1–128 controlled actions from the generated
`graphics` or `physics` projects with matching `pointer.v1` or `launch.v1`
ABIs. The physics build also requires Rust with the wasm32-unknown-unknown
target and locked Cargo dependencies. See `schema browser-inputs` and
`explorer.corpus` in the project registration. Pointer commands take one
step each. Use movement and click for pointer input, and Space or click
to jump in the physics host. The adapter delivers browser input through
Playwright and supplies the same actions and measured canvas dimensions
to the Linux library. Each side runs its own Blood build.

- Integer frame, tick and generation fields compare exactly. Registered
  numeric coordinates compare exactly by default. Repeat `--tolerance`
  once per selected coordinate for an absolute allowance up to 0.01
  pixels. The timeline shows both values even for accepted discrepancies.
- Pointer replay saves each host's pointer, scale, revision and frame
  count in `checkpoint.json` and resumes the suffix in fresh hosts.
  Physics reconstructs the prefix and exercises Rapier save, restore
  and body rebinding in memory. Only the observations persist for physics.
  Each host must reproduce its own observations exactly regardless of
  cross-host tolerance. At index zero the check starts fresh.
- `baseline.json` and `candidate.json` are observation traces for
  `inspect` or the [read-only MCP server](MCP.md). Their state hashes
  fingerprint the observed rows. To rerun, use `diagnose` with the saved
  `inputs.json` and projects. These traces do not contain simulator saves.
- `--pixels` renders the checkpoint input on WebGPU and wgpu-native,
  saving both PNGs and a difference image. `report.json` → `pixels.exact`
  and `pixels.metrics` record unmasked RGBA differences separately from
  the semantic exit code. Check `pixel_exact` and `changed_pixels` in
  stdout as well. Without this option Linux measures submitted
  geometry only. The browser requests SwiftShader. Neither a successful
  semantic comparison nor a particular driver implies identical pixels.
- `manifest.json` hashes the output files. Review the application state
  and inputs before sharing. The browser serves the staged web build
  temporarily on loopback. No remote service or new MCP tool is needed.

## Compare recorded observations

Use this mode when an app already owns its runner. Produce two JSON files
with the same input tape. Save the input array separately as `tape.json`.
For a complete example see [Afterglow](afterglow/README.md).

```json
{
  "format": "bloodsport.observations.1",
  "trace_schema": {
    "id": "meter.1",
    "streams": {"level": {"kind": "event", "type": "number", "per_tick": true}}
  },
  "inputs": [{"delta": 4}, {"delta": -1}],
  "rows": [{"level": 4}, {"level": 3}]
}
```

```sh
tools/cli/bloodsport diagnose --recorded before.json after.json \
  --inputs tape.json --select level --output evidence
tools/cli/bloodsport inspect evidence/candidate.json --stream level --ticks 1:1
```

Each record is limited to 16 MiB and 1–4,096 inputs. Use a stable schema
ID and one typed event per registered field per input. The CLI validates
the entire row shape and compares 1–32 selected streams exactly, including
JSON value types. Keep inputs, schema names and selected values public.
The report includes the records' digests, the full input tape and only the
selected observations. Keep original records and their build receipts for
provenance. Digests alone cannot authenticate an application.

This mode runs no build, replay or restore. The hashes and snapshot payloads
in its inspectable traces cover selected observations only. The report has
`backend: recorded` and `resume_from: null`. Use the application's own host
to collect new evidence. Coordinate tolerances and `--pixels` belong to
live host comparisons.
