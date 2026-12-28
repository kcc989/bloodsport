---
name: bloodsport
description: Build, inspect and validate Bloodsport SDK applications and host adapters. Use for Blood package selection, custom application loops, native replay or WebGPU scenario debugging in a Bloodsport checkout.
---

# Develop a Bloodsport application

Work from a trusted Bloodsport checkout. Keep the CLI location stable
when creating external workspaces. Read `tools/cli/README.md` for protocols
and `docs/SDK.md` for the foundation source kit and host obligations.

For a first cross-host task use the [jump exercise](../../walkthrough/JUMP.md).
Run `python3 tools/cli/walkthrough/jump.py "$(mktemp -d)/jump"` from the
checkout. Read stdout as JSON. Require `status == "passed"`, then compare
`comparisons.control`, `comparisons.failure` and `comparisons.repair`.
Report the first changed observation, input digest and verified suffix.
Keep raster differences separate from the selected gameplay checks.
For an existing application, use its own registered inputs and streams.

For machine-readable failures put `--diagnostics NEW.json` before the
subcommand and retain both compiler streams. Inspect `code`, `exit` and
`details` first. Review recovery argv against the trusted host and project
before running anything. Reproduce a saved invariant failure before editing,
then recheck the same case. See the CLI README for examples.

## Identify the smallest working dependency set

```sh
cli="$PWD/tools/cli/bloodsport"
"$cli" describe
"$cli" api
"$cli" api --guide --package bs_clock --symbol bs_clock.advance
"$cli" api --search bs_clock.advance --limit 3
"$cli" api --examples --package bs_clock
"$cli" api --package input --symbol input.decode
```

For [optional action recording](../../recording/README.md#start-a-meter-app)
read `recorder` in `describe` or the checkout's `api --guide`. Its Python
host metadata is separate from compiler symbols. Use `new APP --kit KIT
--recorder` for the minimal starter. Inside APP run `python3 controls.py
--status`, then use `--sample --save sample.json` and `--replay sample.json`
for a display-free check. Compare all levels and the semantic action digest.
A prerequisite hint never grants input permission. Only start live takes
on explicit request in the focused app. Discard cancelled recordings.
The starter updates its meter while recording. With explicit app frame
capture use `--evidence NEW` on the live take, then `--verify NEW` during
replay. Report the observed prefix separately from the full input count.
To create [a second timeline from the same tape](../../recording/README.md#compare-a-live-take-with-a-replay),
run `python3 controls.py --replay take.json --evidence rebuilt` with a fresh
destination. Label the result offline native, even for browser input.
For two saved timelines use [read-only comparison](../../MCP.md#compare-two-recorded-windows). Verify both pins, select only approved fields and distinguish an incompatible tape or incomplete window from a measured change.

When the app has its own conformance host, use
[recorded diagnosis](../../DIAGNOSE.md#compare-recorded-observations).
Preserve the original evidence receipts. Compare the same input tape and
public stream names with `diagnose --recorded`. Run the application's
recorder again to verify the fix. See [Afterglow](../../afterglow/README.md)
for motion, stereo PCM and paired renderer captures.

When comparing revisions, read `describe` → `diagnose` and inspect both
projects' observation schemas. Select events as well as counters. Run
`diagnose BASE CANDIDATE --inputs drive.json --select STREAM --output NEW`
and inspect `report.json` for the first changed path and verified resume
point. Keep each trace with its own project. See the
[queue migration](../../DIAGNOSE.md) for an event-only failure.

Use [rewind](../../REWIND.md) to restore a trusted physics save within one
exact build. Check `verified_suffix`, then test an alternate `--branch`
from the same checkpoint. Preserve the original build. Use `diagnose`
with a common input log for comparisons across backends or builds.

For generated graphics or physics projects, inspect `diagnose.hosts` and
project `diagnosis`. Start with exact values. Give coordinates an explicit
allowance only when justified. Check the separate visual metrics before
claiming raster agreement. See the [host exercise](../../DIAGNOSE.md#compare-a-browser-host-with-linux).

For a complete regression exercise, run the [Harbour Line walkthrough](../../rail/DEBUG.md).
Use repeated `--select STREAM` on timeline or breakpoint inspection to keep
large event payloads out of the response. The original trace stays intact.

Search returns public signatures, docs and direct example consumers of
matched packages. Verify actual use in source. For a standalone observable
world, follow [Night Rail](../../rail/README.md). Use `test --scenario crossing
--evidence DIR` to collect a timeline, then inspect `train.block` and replay
from the first divergent input before editing the loop.

Run `api --workspace DIR` against the actual kit or app to discover available
packages. Inspect each selected package with `--package NAME`. Read `deps`,
`caps`, `allow_ffi`, the local manifest, signatures and referenced tests.
Use `blood show SYMBOL` from the workspace for implementation details.
A directory name may differ from the package name. For instance, ask for
`bloodsport.audio` to inspect the SDK mixer. Check `docs/REUSE.md` before
adding code or dependencies. Keep notices with copied source. Follow the
existing kit packaging process and verify its checksums when using a kit.

## Make the app own its loop

Choose an existing consumer or create a new sibling workspace in a fresh
directory. Use minimal for the clock, observable for snapshots, decisions
for policy audits, graphics for
WebGPU and physics for a Rapier scene. The following path works without a
browser.

```sh
app="$(mktemp -d)/jobs"
"$cli" new "$app" --template observable
"$cli" doctor --project "$app"
"$cli" describe --project "$app"
"$cli" schema --project "$app"
"$cli" schema inputs --project "$app"
"$cli" api --workspace "$app" --package bs_replay --symbol bs_replay.restore
"$cli" check --project "$app"
"$cli" test --project "$app"
"$cli" test --project "$app" --scenario deadlines
```

Define world storage, input policy, update order and simulation time in
the app. Grant only selected host capabilities. Keep browser objects and
device handles in the host. Pass values and buffers across the ABI and
release resources on teardown. Add a typed test of an application rule.

## Establish reproducibility

Use the generated scenario names only if registered by this app. Preserve
recordings in a new directory. Keep snapshot payloads local unless explicitly
authorized to share them.

```sh
proof="$(mktemp -d)"
"$cli" run --project "$app" --record "$proof/run.json"
"$cli" inspect "$proof/run.json" --list
"$cli" replay "$proof/run.json" --project "$app" --from-tick 1
"$cli" fuzz --project "$app" --seed 12 --on-failure "$proof/failure"
```

Use a resume tick inside the recording. Check the app schema ID before
restoring. Change the ID if the state layout or interpretation changes.
Register progress only if all generated cases should advance the chosen
signal. A stream name and a successful build alone do not prove an app rule.

For a browser project, build into a new output directory, run with
`run --project DIR` and test the actual input path. Use
`explore --project DIR --seed 8 --on-failure NEW_DIR` when registered.
Re-run a failing assertion with `--inputs NEW_DIR/reduced.json --shrink 0`.
For a browser range or progress failure, use
`reproduce --project DIR --bundle NEW_DIR --output REPORT` on Linux.
Exit zero means the failure reproduced. Start exact and record any
coordinate tolerance explicitly. Check the renderer and frame or tick. Distinguish software
rendering from hardware measurements. Use `tools/cli/MCP.md` for read-only
inspection of selected recordings. Keep execution local and explicit.

For local browser state, start `live --project DIR` only on a trusted
registered workspace. Read its ready message. Send `{"op":"get"}`.
When editing is requested, choose only the required session flag,
`--allow-tuning` or `--allow-reload`. Consult `schema inspector --project DIR`
for valid requests. Use the current revision. Confirm the resulting
observation and revision before issuing another edit.

Report the tested project, target, command, seed, assertions, artifacts,
limitations and any unavailable host. For performance claims use measured
reports with the build identity and scope.

## Prepare a minimal reproduction

Use `--isolated` with `run`, `test` or `replay` to stage the application's
declared `isolated_sources`. For exact images add `--capture-failure` to
`explore`, then `--pixels NEW_DIR` to `reproduce`. Inspect the failure
tick, adapter IDs and visual metrics independently of state equality.
Use `--profile-frames N` for up to 128 first-attempt samples.

For an eligible public starter case use
`export-repro --template graphics --bundle DIR --output NEW.zip` or the
physics variant. Inspect the reduced commands and numeric evidence for
sensitive values. Verify a trusted extraction with
`python3 -I run.py result.json` in a fresh directory. Report any missing
dependency or changed behavior. Keep private projects and captures local.

## Reproduce a playable failure

Read `tools/cli/players/README.md` for the Linux and browser prerequisites.
Use `describe` to list players and `schema play-assertions` to validate
additional checks. Use an explicitly trusted adapter with `play --evidence`
and a new output directory. Follow the first failure in `timeline.html`,
inspect `checks.json`, then run `play` with the saved `case.json`. A successful
`replay` proves repeatability even when the expected behavior is wrong.
Review local screenshots and observations before sharing.

For a live session choose a trusted entry from `describe` → `record_players`.
Run `record --adapter PLAYER --suite PLAYER.json --output NEW_DIR` and wait
for `ready`. Send one registered input per JSON line. For Relay start with
`{"input":"route"}`. Check the crossing status before sending
`{"input":"jump","expect":[{"stream":"mission.jumps","values":[1]}]}`.
Read each sample, then send `{"op":"finish"}` and verify the summary and
exit code. Use `play --suite NEW_DIR/case.json --scenario session --adapter PLAYER`
to repeat the checks. Report the first failing action and application tick
separately. Keep incomplete captures out of regression baselines.

For a window-to-browser regression, record Launch with `launch-live`,
then replay with `launch-live-web`. Both use `launch-live.json`. Inspect
saved streams first with `inspect TRACE --timeline --ticks 0:5`. Find a
snapshot with `--breakpoint '{"stream":"scene.position","values":["air"]}'`.
During recording, `{"op":"snapshot","tick":1}` reads an earlier checkpoint.
A live breakpoint ends recording. Check `breakpoint_tick` for a match
and the number of executed inputs before reporting coverage. Compare
the matching PNGs separately from semantic state.

To compare solver behavior, record `terrain-native` and `terrain-web` with
`terrain-web.json` and identical `--fps 30 --frames 30`. Use `manifolds`
with `--graph terrain.bpsc --pose-atol 0 --atol 0` first. Report component
errors before selecting any looser tolerance. Check `sequence.json` for
distinct decoded frames, late frames and max gap. Only claim every slot
passed when `all_slots_met` is true. MCP `--session` is read-only. Enable
individual streams or thumbnails only for reviewed data.

For browser throughput, check `describe.pipeline_players` and run the
[canvas pipeline recipe](../../players/README.md#pipeline-terrain-canvas-readback).
Compare identical action names, frame count and target rate. Report
missed slots, distinct frames and p95 latency. Preserve nonzero results
from `--require-cadence`. Compare `--offline` samples for reproducibility
only. Start exports with `export-session --session DIR --output NEW_DIR`.
Review images and registered inputs separately before opting them in.

## Turn a verified decision trace into a focused regression

Use a fresh directory and a known-good policy. For a generated router,
compare the same readings at inputs 0 and 1. Confirm the tie-break at
station 7 and the weight change that selects station 8. Inspect the audit
before treating any recorded choice as expected behavior.

```sh
proof="$(mktemp -d)"
app="$proof/router"
"$cli" new "$app" --template decisions
"$cli" test --project "$app" --isolated --scenario weights \
  --record "$proof/run.json" --on-failure "$proof/failed"
"$cli" inspect "$proof/run.json" --stream routing.policy --ticks 0:1
"$cli" inspect "$proof/run.json" --stream routing.evaluations --ticks 0:1
"$cli" inspect "$proof/run.json" --stream routing.choice --ticks 0:1
"$cli" replay "$proof/run.json" --project "$app" --isolated --from-tick 1
"$cli" scenario "$proof/run.json" --name priority --through 1 \
  --stream routing.choice --stream routing.eligible --output "$proof/priority.json"
"$cli" build --project "$app" --isolated --output "$proof/bin"
"$cli" play --adapter "$proof/bin/station-router" --suite "$proof/priority.json" --scenario priority
"$cli" bench --project "$app" --isolated --scenario weights --repeat 5 > "$proof/bench.json"
"$cli" summarize "$proof/bench.json"
```

On failure, preserve the original `failed/case.json`. Read the first failed
assertion and compare its expected and actual values with the corresponding
command, policy and observation age. Reproduce with the saved case and the
original scenario name. Avoid regenerating expectations from a failed run.
Report the trace digest and selected input range. Compare benchmark workload,
binary, input and output digests before attributing timing changes to code.

For a native assertion failure with a matching standalone binary, try
`reduce --bundle failed --adapter bin/station-router --output reduced`.
Read `reduction.json` for the original indices and trial budget. Check that
the application policy, failed value and relevant prior state still explain
the issue. Replay the reduced trace, then run `play` with the reduced case
and the original scenario name. Report the observed reduction and any
unchanged history. Avoid claiming a globally minimal cause.

## Explore an application through named controls

Inspect `bloodsport describe --project app` for `search`. Choose an objective
from the application. Try `bloodsport seek --project app --objective signal
--policy breadth --seed 3 --steps 5 --output sweep` for Rail. Read
`sweep/report.json` and replay the selected folder with `--replay sweep/0`
and a fresh output path. Report the actual search budget and result. Use
[local commands](../../SEEK.md) for explicit input or a policy comparison.

For branching experiments, compare fresh and `--checkpoint` with identical
seed, policy and limits. Compare both `trials.json` and `trace.json` before
interpreting `report.json` timings. See [the physics exercise](../../SEEK.md#compare-fresh-and-checkpointed-exploration)
for a native launch build and the exact measurement boundaries.

## Check a repair on the failing inputs

For trusted projects with an `audit` registration, use [seed suites](../../AUDIT.md)
to compare per-step invariants against a working checkout. Inspect the first
failed seed and timeline. Run `audit --replay` before editing and require
`exact_failure: true` with exit 1. After editing use `--recheck` and rerun
the original suite. Report the tested seeds, backend, budget and whether
shortest subsequence status was proved within the failing prefix.

## Select an audited source kit

Run `bloodsport api --guide` for compiler-reported signatures, package
requirements, direct examples and checks. Read host limitations before
choosing a target. Use `describe` → `kit_templates` for the supported
`new --kit` starters. Confirm installed paths with `api --guide --workspace
PROJECT --package NAME`. Follow the [external consumer exercise](../../walkthrough/README.md)
to verify the source lock, run and replay the app, and check telemetry.

For [kit-backed physics](../../walkthrough/PHYSICS.md), select a host kit,
check the pinned Rust toolchain and run the installed `build.py`. Verify
both solver and application hashes in `solver-build.json` and audit the
installed SDK against the trusted kit after building.
