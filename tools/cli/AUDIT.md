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
