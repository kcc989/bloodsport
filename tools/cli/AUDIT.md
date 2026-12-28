# Find and replay public telemetry regressions

Use `audit` to test properties that should hold after every registered input.
Use [seek](SEEK.md) instead when the application needs to offer different
legal controls at each step. An audit assumes any sequence of its registered
inputs is admissible. The application owns the command semantics and bounds.

## Try a known failure

With the [SDK toolchain](../../docs/SDK.md) and Blood 0.0.25 on PATH, run
this from the checkout. The exercise creates two external projects, injects
a deadline bug in the candidate, compares seeds 1, 2 and 3, reproduces the
failure, repairs the candidate and repeats both checks.

```sh
cli="$PWD/tools/cli/bloodsport"
lab="$(mktemp -d)/lab"
python3 tools/cli/debug_audit.py "$lab"
cd "$lab"
cat before/report.json
cat before/2/failure.json
"$cli" audit --project candidate --recheck before/2/failure.json --output confirm
"$cli" audit --project candidate --against reference --seed 1 --seed 2 --seed 3 \
  --steps 8 --budget 24 --output clean
```

Open `before/2/candidate/timeline.html` at input 4. One job is overdue in the
candidate. The reference released it on time. The injected code used a strict
comparison for even seeds. The reducer kept inputs 2 and 4, `enqueue` then
`flush`. The same named assertion fails after the second command in
`before/2/reduced/timeline.html` and `replay/2/candidate/timeline.html`.
See `repaired/2/candidate/timeline.html` for the repaired case. The exercise
leaves the candidate fixed. For your own project, run these commands before
and after editing the app. Choose fresh output directories.

```sh
"$cli" audit --project candidate --against reference --seed 1 --seed 2 --seed 3 \
  --steps 8 --budget 24 --output scan
# On a failing candidate, substitute the reported seed.
"$cli" audit --project candidate --replay scan/2/failure.json --output reproduce
# After editing the candidate
"$cli" audit --project candidate --recheck scan/2/failure.json --output verify
```

A successful reproduction of a violation exits **1** with `exact_failure: true`.
A passing run exits **0**. Invalid arguments, stale registrations, corrupt
cases, execution errors or a mismatch during exact replay exit **2**. Do not
interpret absence of a report as a passing check. A failing reference produces
`reference_failed` and no regression claim. The report lists failing seeds per
invariant for both projects. Each seed has separate timelines and checks.

## Register an application

Add an `audit` object to the generated project's `bloodsport.json`. For this
example the v2 app declares `jobs.overdue` and `queue.pending` as integer
counters with `per_tick: true` in its trace schema. See [the exercise](debug_audit.py)
for the Blood changes. Register only public measurements and input names.

```json
{
  "audit": {
    "protocol": "bloodsport.audit.1",
    "seed_field": "seed",
    "inputs": {
      "idle": {"advance": 0, "delays": []},
      "enqueue": {"advance": 0, "delays": [1]},
      "flush": {"advance": 1, "delays": []}
    },
    "invariants": {
      "deadline": {"stream": "jobs.overdue", "values": [0]},
      "capacity": {"stream": "queue.pending", "within": [0, 32]}
    }
  }
}
```

For each step, the SHA-256 digest of the compact JSON array
`["bloodsport.audit.1", seed, index]` selects an index modulo the sorted input
name count. Optional `seed_field` also passes the unsigned 64-bit suite seed
in each v2 input object. Use an unused field the app decodes. Each assertion
requires one per-step value. Supply one exact typed value in `values`, or
inclusive numeric bounds in `within`. Assertions run in name order at each
zero-based input index. The runner retains the first violation per invariant.

Both projects must declare the same app name, entry, protocols, typed schemas
and audit registration. The runner stages each project's declared sources
and records build file digests. Run only trusted projects. The runner uses
local builds and can execute project code. The evaluator sees only registered
telemetry. The stdio transport validates full adapter responses internally.
No snapshot, private stream, raw input payload or executable path is needed
in a replay case. Replay verifies its digest, registration, seed, ordered
indices and regenerated input names. It requires the same public trace and
failure result. A digest detects accidental changes and does not authenticate
the source of a case.

## Interpret a reduction

The default suite uses seed 0, eight inputs and eight reduction attempts per
failure. Supply up to eight distinct seeds, 1–32 inputs, and 0–64 reduction
attempts per seed. The product of seed count and budget is capped at 128 on
native and 16 on web. Registrations allow 1–32 inputs and 1–32 invariants.
The registration and replay file each have a 64 KiB limit and a public trial
has a 256 KiB observation limit.

The reducer tries nonempty ordered subsequences of the first failing prefix
in increasing length and index order. It preserves the first failed invariant
and requires a passing reference when supplied. A candidate is replayed twice
before publication. `minimal_in_prefix: true` means no shorter subsequence of
that prefix qualified. When the budget runs out the verified prefix is kept
and minimality remains false. The budget counts proposed reductions, excluding
the initial scan, reference checks and final verification. Passing a suite
only covers the sampled sequences and declared invariants.

## Controlled graphics and physics hosts

The generated graphics and physics projects register alignment and extent
checks. Use `--backend native` for a Linux library or `--backend web` for
a controlled Chromium session over loopback. See [host requirements](REWIND.md).
These checks compare numeric measurements. They make no pixel, performance or
hardware claims. The web runner requests SwiftShader and records the reported
renderer. Browser replay may differ numerically from native. Exact replay
will reject such a difference. Use `--recheck` to evaluate the registered
bounds independently.

Run `python3 tools/cli/test_audit.py` for the queue exercise, negative cases,
and a graphics fixture that enlarges a triangle, replays the native extent
failure in Chromium, and verifies the restored source there.

## Locate a changed public failure

Use the same trusted project and reviewed case when checking another build.
For the repaired deadline exercise above, repeat in the lab directory with
fresh output names.

```sh
"$cli" --diagnostics drift.json audit --project candidate \
  --replay before/2/failure.json --output replay-after-edit
# Expect exit 2 on the fixed app. Read the sidecar before continuing.
cat drift.json
"$cli" audit --project candidate --recheck before/2/failure.json --output after-edit
```

The first command asks for the *original failure*. On this repaired app,
`details.tick` is 1 in the reduced input list and `details.source_index` is 4
in the original suite. `details.streams` names the changed public fields at
that input. The second command asks whether the original inputs now pass.
A different failure is still a failing recheck. Both indices are zero-based
input positions, independent of display refresh and physics substeps.

The `bloodsport.diagnostics.1` sidecar leaves the normal stdout, stderr and
exit status intact. Use the numeric exit and code together.

- `invariant_failed` (1) names the first failing seed, rule, stream and input
  index in the evaluated run. For a candidate, review `recovery` for exact
  replay and post-edit recheck argv. Reduction can move the failing input.
- `replay_diverged` (2 for audit) means the recorded public result changed.
  If observations differ, cases with frame fingerprints locate the first
  change even if the same invariant still fails. A historical case with only
  a whole-result digest cannot identify a frame. No tick is invented.
- `stale_schema` or `invalid_schema` (2 for audit) requires the matching
  registration or a corrected contract. Record a new case when changing the
  contract intentionally. Malformed cases fail before sampling.

Only share a reviewed `failure.json`. The app explicitly publishes input names,
invariant names and the streams referenced by their rules. The bounded v1 case
now includes an optional `frames` array with one base64 string per reduced
input. In sorted unique stream-name order, concatenate SHA-256 digests of the
canonical JSON pairs `[public_stream_position, value]` then encode that block.
Position counts only selected observations and preserves ordering changes.
The case contains no raw stream values, commands, source paths or state saves.
Fingerprints can reveal guesses about low-entropy values. Only register public
measurements. Keep sidecars and complete diagnosis directories local, since
they can include paths, full traces, inputs and checkpoints.

Run `python3 tools/cli/test_runtime.py` from the checkout with Linux Blood,
wasm-ld and Playwright Chromium to build an external pointer app, reproduce a
size violation at input 2, compare its browser and native builds, verify a
repair, reject stale contracts and exercise a native queue checkpoint.

## Reduce supervised runtime failures

Use `audit --runtime` for **one seed** of a trusted application with the same
registered input names and public measurements described above. Ordinary
`audit` retains its assertion semantics. Choose fresh output names.

```sh
cli="$PWD/tools/cli/bloodsport"
"$cli" --diagnostics outcome.json audit --project "$app" --runtime \
  --seed 2 --steps 7 --budget 24 --retries 1 --output search
# Only a repeated, confirmed failure produces search/failure.json.
"$cli" audit --runtime --project "$app" --replay search/failure.json --output repeat
# After editing the app, test the exact reduced actions.
"$cli" audit --runtime --project "$app" --recheck search/failure.json --output repair
```

For a registered browser project add `--backend web` on every call. Set
`--timeout-ms` only on the original search. Inspect `report.json` for the trial
order, source indices, confirmed input counts and typed outcomes.

| Exit | Status | Meaning |
| --- | --- | --- |
| 0 | `passed` | Every original or repaired trial completed and met the registered invariants. |
| 1 | `runtime_reproduced` | Search confirmed a reduced or retained case, or exact replay matched it. |
| 1 | `runtime_unresolved` | A recheck still failed. Its reason may differ from the original. |
| 2 | `runtime_unstable` | Confirmations disagreed or a reduction trial timed out. |
| 2 | `runtime_timeout` | Repeated runs hit the same deadline. This cannot distinguish a slow host from a hung application. |
| 2 | `runtime_unconfirmed` | No public input was confirmed before the fault, or a completed run violated an invariant. Use ordinary audit for invariant reduction. |
| 2 | `runtime_diverged` | Fresh replay disagreed with the saved public result. |

Invalid requests and stale or corrupt cases also exit 2. Inconclusive results
never create a failure case. Check the exit status before using any evidence.

Each trial starts a fresh supervised process or controlled Chromium instance.
A signature includes the typed reason, signal, exit code or capped channel
when applicable, the original index of the next unconfirmed input (or the
end of output), and a digest of the last confirmed invariant fields. This
boundary records progress and cannot prove which action caused the fault.
The reducer first tests truncation at that boundary, then tries nonempty
subsequences in increasing length and original index order. A shorter case
must match that signature. Fresh confirmations of the same sequence must
also agree on **every** confirmed public frame. Matching public evidence
cannot distinguish internal bugs that emit the same observations.

`minimal_in_prefix` is limited to that search and signature. Exhausting
the budget can return a longer verified case with the flag false. Each
candidate consumes one attempt, including a truncation probe. A search
runs at most `budget + 2 * (1 + retries)` trials. Replay and recheck run at
most `1 + retries`. Retries default to one, with a maximum of three. The
attempt budget is 0–64 native or 0–16 web. Deadlines range from 100 to
20000 ms per trial, with at most 480000 ms of summed trial allowances.
Build and browser startup are separate. The supervisor requires trusted
applications and cannot isolate filesystem writes or detached sessions.

The bounded `bloodsport.runtime-case.1` envelope binds the backend, declared
sources and driver digest, registration, seeded action selection, limits
and public result. Exact replay rebuilds the registered sources and verifies
this identity. Recheck allows revised sources with a compatible registration.
The case contains input names, hashes and typed outcomes. Review those names
and measurements before sharing. Hashes do not authenticate an artifact,
hide low-entropy fields or guarantee an identical machine or compiler.

Run `python3 tools/cli/test_runtime_case.py` for a standalone Blood assertion
that reduces seed 2 to `arm` and `go` at original indices 2 and 4, an
independent Chromium app, a signal-abort fixture, stale process state and
intermittent deadlines. The test runs real processes and also checks
altered signatures, stale sources and repaired rechecks.

## Compare two builds on the same registered actions

Use two trusted, independent source trees. The CLI stages and rebuilds
both on one backend, then starts a fresh supervised trial for each sample.
The action file is a JSON array of 1–32 **names** from the application's
`audit.inputs`. No commands or executable paths come from the receipt.

```sh
cli="$PWD/tools/cli/bloodsport"
lab=$(mktemp -d)
"$cli" new "$lab/old" --template graphics
cp -R "$lab/old" "$lab/new"
cd "$lab"
printf '%s\n' '["sample0","sample1","sample2"]' > drive.json
"$cli" audit --runtime --against old --project new --actions drive.json --output clean
# Edit new/app/lib.blood, keeping the registration compatible.
"$cli" --diagnostics comparison.json audit --runtime --against old --project new \
  --actions clean/actions.json --pin clean/receipt.json --output edited
```

Use `--backend web` on **both** invocations for Chromium. Produce separate
native and browser receipts. To compare different hosts directly see
[diagnose](DIAGNOSE.md). Choose a single optional `--seed` for applications
that declare a seed field. This mode uses the exact action order in the file.
For automatic input generation and minimization omit `--against` and
`--actions`.

Read `report.json` or stdout. `first_divergence.tick` is a zero-based input
position. It names the action and changed fields with their old and new
digests, or the first missing public response. A missing response locates
the observed boundary only. An exit after the last response has no new tick.
`results.candidate.violation_tick` identifies the first failed invariant,
which can be later than the first changed observation. Only registered
invariant fields participate. A matching result says nothing about private
state or unobserved behavior.

| Verdict | Meaning |
| --- | --- |
| `matched` (0) | Both pass with the same public evidence and no requested timing separation detected. |
| `behavioral_regression` (1) | The reference passes and the candidate repeatedly violates a rule or fails after confirmed progress. |
| `behavior_changed` (1) | Both pass but a public field changed. Review whether the change was intended. |
| `performance_only` (1) | Public behavior matches and all timing samples separate by the requested margin. Check `candidate_timing` for faster or slower. |
| `schema_changed`, `environment_mismatch`, `stale_receipt` (2) | The registration, host or pinned evidence differs. Restore compatibility before drawing conclusions. |
| `runtime_timeout`, `runtime_unstable`, `runtime_unconfirmed`, `reference_failed` (2) | Inconclusive. No new reference receipt is issued. |

Use `--diagnostics NEW.json` for typed early errors. After a difference, the
suggested retry reads the saved action file and reference receipt. A receipt
binds the input names, seed, deadline, contract, source and built-file hashes,
reference observations, platform and tool identities. Web checks also record
the browser version and a digest of the reported renderer. Pinning allows
candidate edits for repair, and rejects a different build for unchanged
candidate sources. A changed reference requires a new comparison baseline.
Checksums detect drift. They cannot authenticate projects or establish
identical physical hardware, load or scheduler behavior.

The default is three trials per side in alternating order. Use
`--retries 1..3` for two to four. Add `--timing-ms 150` for an explicit
whole-sequence margin with at least three trials on each side. Native samples
include process startup, transport and validation. Web samples cover the
controlled action loop after page setup. Inspect the individual
`samples_ns` values. This small comparison cannot establish sustained
performance or a frame-rate target. Per-trial deadlines are 100–20000 ms,
excluding compilation and browser startup. Use only trusted apps.

`python3 tools/cli/test_runtime_pair.py` exercises a fault at input 2 and
a repaired replay on both backends. It also tests a changed compiler,
invalid receipt, changed registration, timeout, missing response and a
deliberately delayed browser host with unchanged public fields.

## Profile registered phases across builds

In both controlled graphics or physics projects add this field inside the
existing `audit` object in `bloodsport.json`.

```json
"phases": {"input": "pointer", "step": "geometry"}
```

Select one or both boundaries. Supply unique public labels of 1–48 ASCII
letters, digits, dots, underscores or hyphens starting with a letter.
Labels appear verbatim in evidence. Keep private identifiers out of them.
The controlled adapters own these boundaries. A label such as `geometry`
covers the entire step. It cannot isolate a particular function in that
step. Stdio apps have no controlled step boundary.

```sh
printf '%s\n' '["sample0","sample1","sample2"]' > drive.json
tools/cli/bloodsport audit --runtime --project new --against old \
  --backend native --actions drive.json --profile-phases --timing-ms 60 \
  --output before
# After editing new, keep the host, trial count, margin and action order fixed.
tools/cli/bloodsport audit --runtime --project new --against old \
  --backend native --actions before/actions.json --profile-phases --timing-ms 60 \
  --pin before/receipt.json --output after
```

For Chromium substitute `--backend web` on both commands with fresh output
directories. Use only trusted local applications. Each host runs one discarded
warmup pair followed by three measured pairs (four with `--retries 3`).
Order alternates. Each trial starts a fresh process or page, so warmup can
prime system caches but cannot preserve an application's JIT state.
The warmup must match the measured public observations on each side.
At most 32 actions × 2 phases × 4 trials = 256 measured durations per side.
The pin also checks a digest of available CPU model, kernel release,
CPU count within affinity and Linux cgroup CPU quota. This cannot control
other workloads, thermal effects or CPU scheduling.

Both adapters use host monotonic elapsed time. Waiting and preemption count.
No GPU timestamp queries or CPU thread-time counters are involved.

| Boundary | Native Linux | Chromium |
| --- | --- | --- |
| `input` | Apply pointer and content commands | Dispatch browser mouse and key events |
| `step` | Process ABI input, step and extract observations | Playwright round trip through step and public observation confirmation |

In phase mode `--timing-ms` applies to each phase at each action.
Whole-sequence `samples_ns` remain contextual. Inspect `profile.samples`
for the registered label, tick, paired timings and median paired delta.
Only identical, passing invariant observations permit timing attribution.
A slower cell requires the fastest candidate to exceed the slowest reference
by at least the margin. Faster uses the reverse comparison. Such a cell
yields `performance_only` with direction `slower`, `faster` or `mixed`.
A large paired difference without full separation is `inconclusive`.
Otherwise the cell is `within_margin`. When no cells separate, the public
verdict is `matched`. Check `profile.status` for inconclusive timing before
calling a fix verified.

Run `python3 tools/cli/test_phase_profile.py` to inject extra Blood work
at the third action, compare native and Chromium builds independently,
then restore the source and replay with pinned receipts.

## Measure work and waits within a step

Generate a standalone instrumented graphics app. The script calls the public
CLI and copies the marker implementation into the project. Run from the SDK
root with fresh paths. Linux needs the Blood toolchain, a C compiler and
GNU ar. Chromium needs the usual controlled web dependencies.

```sh
python3 tools/cli/phase_example/create.py old
cp -r old new
tools/cli/bloodsport test --project new
printf '%s\n' '["sample0","sample1","sample2"]' > drive.json
# Edit the marked intervals in new/app/lib.blood before comparing.
tools/cli/bloodsport audit --runtime --against old --project new \
  --actions drive.json --profile-phases --timing-ms 80 --output native
tools/cli/bloodsport audit --runtime --against old --project new \
  --actions drive.json --profile-phases --timing-ms 80 --backend web --output browser
```

Read each `report.json` under `profile.samples`. Filter for
`boundary == "subphase"` and `status == "slower"` to find affected child
intervals. Repair and repeat with `--pin native/receipt.json` or the browser
equivalent, using a fresh output directory. The automated exercise
`python3 tools/cli/test_subphases.py` injects a slow loop into the first
interval only at `sample2`, checks the registered observations and pinned
repair, then deliberately violates marker order on both hosts.

Register the same public labels on both sides in `bloodsport.json` under
`audit`. This example has two work intervals.

```json
{
  "phases": {"step": "draw"},
  "subphases": [
    {"label": "radius", "kind": "work"},
    {"label": "submit", "kind": "work"}
  ]
}
```

* Place `mark(0)` and `mark(1)` around the first interval, then `mark(2)`
  and `mark(3)` around the second. Use 1–8 synchronous sibling intervals
  on the step thread. Each marker must occur exactly once in increasing
  order on every step, including warmup. Missing, extra, reversed and
  overlapping records invalidate the profile with `invalid_phase_stream`.
  For skipped work emit adjacent markers. Never use these probes across
  threads or asynchronous callbacks.
* Use `kind: "wait"` for a known synchronous wait. Both kinds measure
  elapsed time and can include preemption or blocking. Work labels do
  not guarantee active CPU consumption. The enclosing step includes
  all child intervals, unmarked gaps, instrumentation and host overhead.
  **Never add the enclosing duration to its children.** No GPU execution
  or asynchronous overlap is inferred.
* Native markers use `CLOCK_MONOTONIC`. Chromium uses `performance.now()`
  inside the page. Durations are reported in ns, with browser precision
  often around 100 µs. Very short spans may measure zero. Only differences
  within one clock are used. At most 1,024 measured child durations per
  side are retained. Evidence excludes raw timestamps and source text.
* The [generator](phase_example/create.py) shows the complete adapter.
  The Linux builder compiles the trusted application's `app/markers.c`
  into a static library using `app/package.native`. The Blood reader
  exposes relative timestamps for slots 0–15, count at 16 and reset at
  17. Web code forwards the same numeric markers to the synchronous
  host callback during profiling. Include the marker files in
  `isolated_sources` so the reference receipt covers the instrumentation.

## Profile a source-kit physics application

From the SDK checkout run these commands with new destinations.

```sh
python3 scripts/sdk.py /tmp/physics.tar.gz --with-hosts
python3 tools/cli/phase_example/run_physics.py /tmp/physics.tar.gz /tmp/drop --web
```

Omit `--web` for Linux only. Use trusted sources and the
[physics starter dependencies](README.md), including Blood 0.0.25, Rust
1.95.0, Clang and GNU ar. The web run also needs the Rust WASM target,
wasm-ld, Playwright and Chromium. Allow time for the first Cargo builds.
Each experiment keeps its own Rust dependency cache under the output
directory. All projects include the installed source kit and build script.

Open `/tmp/drop/reference/app/scene.blood`. Its loop takes eight fixed
Rapier steps per input. Five frames allow a body to land. At input 5 a
Space event launches it. The app applies controls, steps physics, casts
a downward ray excluding itself and prepares triangle geometry. The
candidate repeats the ground query 1,200,000 times on launch. The
repaired project restores one query. No SDK package changes are needed.

* Compare `native-candidate/report.json` and `native-repaired/report.json`
  (also `web-*` with Chromium). The exercise requires the slowdown to
  localize to `sense` at input 5. It replays the saved actions and pins
  each backend's reference receipt. Exact per-input hashes cover tick,
  projected height, radius and alignment error. Comparisons are within
  one backend. Neither private solver state nor pixels are compared.
* Read `cost.json` for paired native marker overhead. A second export in
  the same library runs the same frame code with the marker calls removed.
  One warmup pair precedes seven alternating pairs of 21 fresh-world
  sequences. Each must emit the same geometry digest. Each side uses
  its median sequence total. The reported median of paired differences
  measures thread CPU time per frame including marker reset and
  the frame call. It excludes result extraction, compilation, world setup
  and rendering. Inspect the individual deltas for noise.
* Each marked row has median `elapsed_ns` and `thread_cpu_ns` by interval.
  Linux uses CLOCK_MONOTONIC and CLOCK_THREAD_CPUTIME_ID. Elapsed time
  includes waiting and preemption. Clock reads add cost. Small differences
  between these clocks cannot identify a particular wait. Chromium
  reports elapsed spans only. The inclusive host step may include
  Playwright traffic and software rendering. Geometry preparation ends
  before browser submission. No GPU or browser thread CPU timing is inferred.

To inspect the injected candidate's native thread cost separately, run

```sh
python3 /tmp/drop/candidate/build.py --target native --output /tmp/drop/fault-build
python3 tools/cli/phase_example/cost.py --single /tmp/drop/fault-build > /tmp/drop/fault-cost.json
```

Use the reference for overhead estimates. Repeating a million queries
makes the candidate's whole-frame differences especially sensitive to noise.
