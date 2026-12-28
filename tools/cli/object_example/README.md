# Inspect a public object and replay a preset

Use the trusted graphics starter outside the checkout. The native adapter
executes the Blood shared library and captures offscreen bgpu
readback. The Chromium adapter loads the WASM build from a local route
and captures only the canvas. Neither starts a listening server. Follow
the [graphics prerequisites](../README.md) including Clang 19, Pillow,
bgpu v0.1.4 and Playwright Chromium.

Build the native image program first. The build takes a minute or more, and
the players have a shorter time limit. The program stays in `target/packet`
until its sources change.

Run from the SDK root. The adapters expect these project and build names
relative to the current directory.

```sh
python3 tools/cli/failure_pixels.py
cli="$PWD/tools/cli/bloodsport"
demo="$PWD/tools/cli/object_example"
cd "$(mktemp -d)"
"$cli" new app --template graphics
for host in native web; do
  "$cli" build --project app --target "$host" --output "$host-build"
  "$cli" record --suite "$demo/suite.json" --adapter "$demo/$host" \
    --output "$host" --allow-tuning <<'JSON'
{"input":"left"}
{"op":"tune","preset":"compact","after":0}
{"input":"right"}
{"op":"object","name":"shape","tick":1}
{"op":"tune","preset":"full","after":2}
JSON
done
"$cli" inspect native/trace.json --object shape --ticks 1:1
"$cli" replay native/trace.json --adapter "$demo/web" --allow-tuning
"$cli" replay web/trace.json --adapter "$demo/native" --allow-tuning
```

The historical query at tick 1 reads radius 72 and scale 0.5, even after
the pointer moved again. Queries do not step the app. The four actions
produce four PNGs, a local timeline, a replay trace and six assertions.
Replays verify input and state hashes, snapshots and typed streams.
Rendering may vary across drivers. Replay makes no pixel equality claim.

## Register an application

In your [suite](suite.json), put `objects` and optional `presets` inside
`trace_schema`. Objects project 1–16 registered per-tick scalar streams.
Use up to 16 objects and 32 presets. Names start with an ASCII letter and
use up to 64 letters, digits, dots, underscores or hyphens. Each projected
field map fits in 8 KiB. The CLI checks the saved schema digest against
the registration in the trace. This detects drift, without authenticating
the recording.

The local `ready` message lists ordinary input actions, objects and enabled
presets. Each preset names one reserved adapter action in `record_actions`
and the expected numeric readback. Implement the action in application
code with explicit bounds. The controller sends only its name. No arbitrary
value, expression, file or memory location is accepted. In this example
the existing content hook applies the new scale to the current pointer.

`tune` requires `--allow-tuning` and the latest confirmed zero-based tick.
It advances the app once, adds a readback assertion and stops on an
unconfirmed value, retaining failure evidence. Raw input and paced sequence
requests cannot invoke reserved presets. Replaying a trace containing
presets also requires `--allow-tuning`. The session accepts up to 64
actions, 256 non-finish operations and 64 KiB per request. Inspect up to
64 ticks per object query on disk.

The local controller and artifacts contain all registered signals and
replay snapshots. Treat them as private. Choose trusted programs and
recordings only. The switches guard cooperating adapters and provide no
sandbox. To share selected values through the optional read-only MCP
server, follow [the explicit session allowlist](../MCP.md#share-a-public-object).

Run `python3 tools/cli/test_objects.py` from the checkout with MCP installed
for the real two-host and stdio client exercise.

## Compare components and track replacement

Use the same working directory, builds and shell variables as above.
The [selection suite](selection.json) adds a selection object whose lifetime
is independent of the drawn triangle. A left or right movement acquires
the selection, clearing it recenters the pointer, and selecting again
allocates a fresh generation.

```sh
for host in native web; do
  "$cli" record --suite "$demo/selection.json" --adapter "$demo/selection-$host" \
    --output "selection-$host" --allow-tuning <<'JSON'
{"input":"left"}
{"op":"tune","preset":"compact","after":0,"generation":1}
{"op":"diff","name":"selection","before":0,"after":1,"component":"appearance","properties":["shape.radius"],"generation":1}
{"input":"clear"}
{"input":"right"}
{"op":"diff","name":"selection","before":0,"after":3}
JSON
done
"$cli" inspect selection-native/trace.json --object selection --diff --ticks 0:1 \
  --component appearance --select shape.radius --generation 1
"$cli" inspect selection-web/trace.json --object selection --diff --ticks 0:3
"$cli" replay selection-native/trace.json --adapter "$demo/selection-web" --allow-tuning
"$cli" replay selection-web/trace.json --adapter "$demo/selection-native" --allow-tuning
```

The first comparison reports radius 144 → 72. The second reports
`recreated` and no property deltas. The object name now refers to generation
2. A comparison pinned to generation 1 or a generation-1 edit at tick 3
is refused. Look up each endpoint's zero-padded PNG using its tick.
Both endpoints carry the input and state hashes, recorded PNG SHA-256 and
verified decoded RGBA SHA-256. Keep the PNGs beside the trace. Recordings
predating per-tick PNG receipts need a fresh capture for this comparison.

* In `trace_schema.components`, register up to 16 named groups per public
  object. A group selects 1–16 of its public properties. Repeat `--select`
  for an exact subset. Unlisted fields and properties from another group
  are refused. Values use exact canonical JSON comparison.
* In `trace_schema.identities`, map each tracked object to a public
  per-tick integer stream. Choose positive generations below 2⁵³ that
  increase on replacement. Zero denotes absence. Reusing a deleted
  generation or moving backwards invalidates the history. The app must
  advance the generation even if a replacement occurs between samples.
* Compare two increasing action indices in the same 1–64 tick session.
  Only `same` and `untracked` compare properties. Without a generation
  registration, `untracked` makes no claim about continuity. Other endpoint
  pairs report `created`, `deleted`, `absent` or `recreated`.
* Include an `object` in a preset to require both a current tick and a
  live generation. The controller verifies the generation and value after
  dispatch. Identity fields cannot be presets. Ordinary inputs still
  follow application rules. Diff requests never invoke the player.

Run `python3 tools/cli/test_object_diff.py` from the checkout to exercise
both hosts, MCP, stale identities, hidden properties and corrupted PNGs.

## Sweep registered presets

Keep the two builds and shell variables from the first example. Compare
three scale presets using the same two seeded cursor movements on both
hosts. Recheck the native receipt, then replay a single Chromium trial
on native.

```sh
for host in native web; do
  "$cli" record --suite "$demo/sweep.json" --adapter "$demo/sweep-$host" \
    --sweep "$demo/plan.json" --allow-tuning --private-traces --output "grid-$host"
done
"$cli" record --suite "$demo/sweep.json" --adapter "$demo/sweep-native" \
  --sweep grid-native/receipt.json --allow-tuning --output verified
"$cli" replay grid-web/01.trace.json --adapter "$demo/sweep-native" --allow-tuning
```

The [application](player.py) measures the absolute error in the gap
between the triangle and the nearest left or right viewport edge,
`abs(min(x, 640-x) - radius - 50)`. The target is a 50-pixel margin.
Seeds 2 and 3 exercise x positions 140 and 180. The mean errors in
ascending order are medium 20 px, full 34 px and compact 38 px. This
ranking describes only the selected metric.

1. In [the suite](sweep.json), declare a `record_sweep` revision, tracked
   object, numeric preset field and initial value, eligible public metrics,
   setup action and 1–32 ordinary actions in the corpus. Supply stable
   adapter provenance including build identity. Bump the revision when
   changing the contract.
2. In [the plan](plan.json), pin that revision and the expected object
   generation. Choose 2–8 distinct registered presets for the field and
   1–4 distinct unsigned 64-bit seeds, up to 16 trials. The audit generator
   hashes each seed and step index to choose from the sorted corpus. Seeds
   control the input sequence only. The app owns all internal randomness.
3. Tick 0 runs setup. Tick 1 applies one preset through the normal tuning
   permission and readback checks. The next 1–6 actions run in order.
   Pick up to three increasing capture indices, or use `"frames":[]`.
   Ranking averages the final numeric observation over seeds, using exact
   decimal fractions before displaying means. Choose `min` or `max`.
   Ties retain candidate order.

Each trial starts a fresh process and replays in another. The CLI checks
the initial setup of each trial against the baseline and probes again after the
last trial. Use only trusted, session-local changes. Process restart cannot
undo external writes. Each record and replay command has a 60-second
limit. Results appear in a new directory only after all trials pass.

* `report.json` contains the plan, ranking, individual scores, input and
  result hashes and selected PNG references. Trial numbers start at zero
  in seed order, then candidate order. PNGs are re-encoded without metadata.
  Review visible app pixels before sharing.
* `receipt.json` binds the plan to the suite, adapter, declared provenance,
  baseline and semantic results. Pass it to `--sweep` on the same host
  to detect drift. The replay binding excludes pixels. A separate evidence
  checksum covers the report including selected frame hashes. These checksums provide
  no authentication.
* Omit `--private-traces` to discard raw inputs, snapshots and unselected
  telemetry. Enable it for direct replay of numbered local traces.
  Keep those files private. MCP remains read-only.

Run `python3 tools/cli/test_sweep.py` from the SDK checkout for the
external build, capture, replay, stale receipt and privacy checks.

## Compare two recorded builds

Run the preceding sweep in two build directories. Keep each registration
file alongside its build. In this example both builds use the same
`sweep.json`. From the directory containing `old` and `new`, run

```sh
"$cli" compare old/grid-native new/grid-native \
  --sweeps "$demo/sweep.json" "$demo/sweep.json" --output comparison
```

The command reads local evidence only. It checks each suite against its
own receipt, regenerates the action hashes, verifies scores and ranking,
and decodes every selected PNG. Preserve both original directories.
`comparison/comparison.json` gives each frame's tick, file relative to
its own directory, dimensions and decoded RGBA hash. The report digest
covers the canonical JSON excluding the top-level `sha256`. Repeating
the comparison without `--output` prints the same JSON. To repeat the
underlying runs, supply each build's own receipt to `record --sweep`
in its original build environment. Older receipts lacking
`evidence_sha256` support semantic replay but need a new recording for
frame verification.

* Match trials by unsigned seed and preset name. Either list can be
  reordered. Missing or added entries appear under `coverage`. Changes
  to metric name or definition, registration, direction, generation,
  step count or capture indices produce `incompatible` with no deltas.
  Registration matching uses the entire canonical suite. Update the
  revision when metric code changes meaning or units.
* Compatible pairs report candidate minus baseline per trial and per
  preset mean. Status prioritizes `metric_changed`, then
  `observations_changed` (trace input, state or public field hashes),
  then `frames_changed` (exact decoded pixels or size). Inspect all
  three counts. Drivers can change pixels independently of scores.
  Build and adapter digests identify the evidence without assigning a
  cause to a difference.
* Exit 0 indicates `equal`. Changes or incompatible pairs return 1 with
  JSON. Invalid evidence returns 1 with a diagnostic on stderr and no
  comparison. Checksums detect accidental changes and do not authenticate
  sources.

Run `python3 tools/cli/test_sweep_compare.py` in the checkout to build
two separate apps for native and Chromium. The second app increases
radius only when x is below 160. Three of six trials change on each
host. Mean error changes by −8 px for compact, +20 px for full and
+15 px for medium. The fixture also changes registration and metric
type independently of the geometry test.

## Find the first public difference

Opt in by adding `timeline` to `record_sweep` in the application suite.
List 1–4 distinct numeric fields on the registered public object, including
the chosen metric. This authorizes recording those values at every action
and naming the action in a divergence report. Use public action names.
Each trial has at most eight samples including setup and preset, with
up to 16 trials. The [example suite](timeline-suite.json) exposes only
`shape.scale` and `layout.error`.

With separate builds in `old` and `new`, run these commands from their
parent directory. The CLI and example paths must be absolute.

```sh
suite="$demo/timeline-suite.json"
for side in old new; do
  (cd "$side" && "$cli" record --suite "$suite" --adapter "$demo/sweep-native" \
    --sweep "$demo/timeline.json" --allow-tuning --output timeline)
done
"$cli" compare old/timeline new/timeline --sweeps "$suite" "$suite"
```

Each paired trial now includes two entries.

* `first_public` gives the earliest unequal sample across the listed
  fields. It identifies the zero-based tick, regenerated action and
  changed fields with both values and their numeric differences.
* `first_metric` gives the earliest change in the score field, even
  when the final scores agree. Look up the same tick in `frames` for
  selected visual evidence. A null entry means the corresponding values
  matched throughout the sampled actions. Other state hashes or pixels
  may still differ. Both entries are omitted for suites without a timeline.

The report binds the timeline to the build provenance, registration,
object generation and receipt. Comparison verifies sample counts,
types, final score and input sequence. It never opens private traces.
The first sampled difference identifies an observation boundary. Assigning
a cause requires inspecting the application.

Run `python3 tools/cli/test_sweep_timeline.py` to exercise both hosts.
The second app enlarges the triangle when x is below 160. At preset
medium, `near` changes margin error from 18 to 72 px. Seed 0 first
differs at tick 2 and returns to the original score after `left`.
Seed 5 first differs at tick 3, the final action. The mean increases
by 27 px. Compact's public values match on both seeds because the
absolute margin error is unchanged, even as its pixels change.

## Reduce a paired divergence

Use the two timeline directories above and the same trusted adapter
in each build root. Reduction launches both applications locally.
Keep the registration, original evidence and builds available.

```sh
set -- --sweeps old/timeline new/timeline --roots old new \
  --suite "$demo/timeline-suite.json" --adapter "$demo/sweep-native" \
  --allow-tuning --preset medium --seed 5 --attempts 4
"$cli" reduce "$@" --output short
"$cli" reduce "$@" --verify short/reduction.json --output repeat
cmp short/reduction.json repeat/reduction.json
```

Use `sweep-web` with Chromium recordings. Each root must expose the
same files as when recording. The adapter, registration, setup and
declared build provenance must agree with the original receipts. A
repaired build needs its own sweep. Compare that with the reference
to verify the repair.

The CLI fixes setup and the registered preset. It regenerates the selected
seed's 1–6 ordinary corpus actions, then uses the audit reducer to try
nonempty subsequences in increasing length and source-index order.
`kept` gives zero-based indices into those ordinary actions. A match
requires the same first public and first metric action names and changed
values on both sides, plus both exact final scores. Tick positions may
move. This mode requires a public difference. The result describes
one seed and preset within a sweep. Other seeds and the full ranking
are outside the reduction.

All trials run through record and exact replay on each side, including
a fresh source check and a final repetition. A failed action assertion,
timeout or replay error stops the search. Use trusted, session-local
adapters. Each record, replay or setup probe has a 30-second default
limit (`--timeout-ms` accepts 1–60000). The search budget is 0–8 pairs
(default 4), excluding the source and confirmation pairs. Every pair
runs two records and two replays. Four setup probes bracket the search.

`shortest_verified` refers only to ordered nonempty subsequences of
the original ordinary actions with fixed setup and preset. When the
budget runs out before proving a shortest match, the report retains
the full sequence and sets this flag to false. The output contains
public differences, selected indices, scores and evidence digests.
Private recordings stay in temporary directories. Verification repeats
the search against the supplied sources and checks the entire result.
A reduced sequence provides a reproduction, without establishing cause.

Run `python3 tools/cli/test_sweep_reduce.py` for the external two-host
fixture. Seed 5 keeps only `near` and moves the divergence from tick 3
to tick 2. Seed 0 needs both `near` and `left` to preserve its temporary
difference and equal final scores.

## Inspect reduced frame differences

Use the same two build roots and timeline recordings as above. Add
`--pixels` to keep visual evidence from the final confirmation.

```sh
set -- --sweeps old/timeline new/timeline --roots old new \
  --suite "$demo/timeline-suite.json" --adapter "$demo/sweep-native" \
  --allow-tuning --preset medium --seed 5 --pixels
"$cli" reduce "$@" --output visual
"$cli" reduce "$@" --verify visual/reduction.json --output repeat-visual
```

The search still compares public observations and final scores. A
pixel-only trial needs [visual-only reduction](#shorten-a-render-only-reproduction).
Within a reduction a
frame can show `equal`, `pixels_only`, `public_only` or `public_and_pixels`.
Public changes refer to the application's selected timeline fields at
that tick. Pixel classification always uses exact visible RGBA values.

The original sweep plan controls capture selection. Only selected actions
that survive deletion get PNGs. Seed 5 keeps the action from source tick
3 at reduced tick 2, so look for `02-baseline.png`, `02-candidate.png`
and `02-diff.png`. If no selected action survives, the frame list is empty.
The reduced images come from the fresh shortened run. Original image
receipts are linked separately by source tick because prior actions
may affect rendering. The example uses offscreen native readback and a
Chromium canvas. Review visible pixels before sharing.

The receipt checks the original selected frames, reduced file hashes,
decoded RGBA hashes and diagnostic map. Verification repeats the full
search and requires an exact report, including reproduced images.
Keep the three PNGs per selected tick beside `reduction.json`.
The diff shows interior changes in pink, shared edges in orange and
accepted edge changes in teal.

Default comparison is strict. For small software raster differences,
`--edge-tolerance 1` allows a one-level RGB change only near a shared
high-contrast edge. Values 1–8 are supported. No alpha allowance
applies, and the entire allowance is rejected above 0.5% of the frame.
`within_tolerance` and `metrics.changed_pixels` reflect this diagnostic
policy. The exact count, public signature and replay checks remain strict.
A tolerance result alone cannot identify a driver as the cause.

Run `python3 tools/cli/test_sweep_reduce.py` to test both hosts, a
color-only recovery frame, a changed metric with identical pixels,
receipt tampering, bounded edge tolerance and a repaired rebuild.

## Diagnose a render-only change

Choose `reduce --visual-only` when a trial's public timeline and
observation hashes agree but its rendered output may have changed.
By default the command keeps every action in the selected trial. It checks the
original captures against freshly decoded pixels before applying the
comparison policy. Add an explicit attempt budget to search shorter sequences.

Use independently built graphics starters under `old` and `new`. From
their parent directory, with absolute CLI and demo paths, record each
side using the renderer-aware adapter. Here both builds use native
offscreen readback. Set `host=web` and repeat for Chromium WebGPU.

```sh
host=native
suite="$demo/timeline-suite.json"
adapter="$demo/visual-$host"
for side in old new; do
  (cd "$side" && "$cli" record --suite "$suite" --adapter "$adapter" \
    --sweep "$demo/timeline.json" --allow-tuning --output "run-$host")
done
set -- --visual-only --sweeps "old/run-$host" "new/run-$host" \
  --roots old new --suite "$suite" --adapter "$adapter" \
  --seed 5 --preset medium --allow-tuning
"$cli" reduce "$@" --output "diagnosis-$host"
"$cli" reduce "$@" --verify "diagnosis-$host/reduction.json" --output "repeat-$host"
```

Each adapter must provide a stable `provenance.renderer` object with
nonempty string entries `api`, `adapter` and `runtime`. Include other
relevant version strings if available. Native reports the observed
wgpu adapter, type and library digest. Chromium reports the page's
WebGPU adapter and browser version. The CLI checks provenance against
each recording and requires matching renderer identity across the pair.
It exports the identity digest only. Different builds can use different
shaders or application binaries. Re-record after adapter changes. A
renderer label alone cannot establish why pixels changed.

* Default comparison covers the entire frame with zero tolerance.
  Use `--mask include.png` for a same-size binary grayscale PNG up to
  8 MiB. White includes pixels. Black excludes pixels and blanks that
  area in the new evidence images. Original sweep images stay intact.
* `--channel-tolerance 1` allows one level per RGBA channel. The range
  is 0–8. Optional `--edge-tolerance` must exceed this setting and
  applies only to shared edges under the existing edge budget.
  Verification requires the same mask bytes and tolerances. Neither
  setting relaxes source frame verification.
* Read `diagnosis.first_exact` for the first selected tick and action
  with an included pixel change, and `diagnosis.first_outside_policy`
  for the first change beyond tolerance. At most three selected frames
  in one trial of up to eight actions are checked. Unsampled ticks
  remain unknown. Status is `different`, `within_tolerance`, `masked_only`
  or `equal`. Exit 0 means diagnosis completed. Gate on the JSON status.
  A mismatched recording or renderer fails without publishing evidence.

Run `python3 tools/cli/test_sweep_visual.py` to build a color-only
regression in both hosts. With seed 5 the triangle changes color on
`near` at tick 3. Restricting the mask to the right side of the screen
excludes that change. The test restores the original source, rebuilds,
rejects the old receipt and confirms equality with fresh recordings.

## Shorten a render-only reproduction

Use the recordings and shell variables from the previous example. Supply
`--attempts` explicitly to enable the visual search.

```sh
set -- --visual-only --attempts 4 --sweeps "old/run-$host" "new/run-$host" \
  --roots old new --suite "$suite" --adapter "$adapter" \
  --seed 5 --preset medium --allow-tuning
"$cli" reduce "$@" --output "short-$host"
"$cli" reduce "$@" --verify "short-$host/reduction.json" --output "verify-short-$host"
```

The reducer first confirms both complete recordings against their
receipts. If all selected frames match, or the supplied mask and
tolerances exclude the differences, it reports no eligible signature
and stops. The original diagnosis remains available without `--attempts`.

For each candidate, both hosts must agree on the trial observation hash.
Each side's public timeline must also match its original values at
every retained source tick. The first selected frame outside policy
must still be the same occurrence of the same action. Its signature
pins the renderer, policy, image size, changed count and exact decoded
hashes of both included images and their diff. The policy can select a
difference for investigation. It cannot relax the signature match.
Only the confirmed run's selected images remain in the output.

Compare `visual_source.pixel_signature` with `reduced.pixel_signature`.
For the color fixture, deleting the redundant first movement retains
`near` at source tick 3 and moves it to tick 2. Each build reproduces its own
image after deletion. The two builds continue to render differently.

The 0–8 attempt limit counts shorter pairs. The complete source and
final confirmation run separately. `shortest_verified` covers only
nonempty ordered subsequences of the ordinary inputs with fixed setup
and preset. If the search exhausts its budget, it keeps the full
sequence without claiming a shortest match. The receipt verifies the
same budget, mask, tolerances and results on a fresh run. Unselected
frames and other input sequences are outside this proof.

## Group render-only failures across seeds

Use two independently built graphics starters and the renderer-aware
adapters above. Pick one preset. The [batch plan](batch.json) supplies
four seeds. Each host gets a separate set of receipts.

```sh
host=native
suite="$demo/timeline-suite.json"
adapter="$demo/visual-$host"
for side in old new; do
  (cd "$side" && "$cli" record --suite "$suite" --adapter "$adapter" \
    --sweep "$demo/batch.json" --allow-tuning --output "sweep-$host")
done
set -- --visual-only --batch-limit 4 --preset medium --allow-tuning \
  --sweeps "old/sweep-$host" "new/sweep-$host" --roots old new \
  --suite "$suite" --adapter "$adapter"
"$cli" reduce "$@" --output "groups-$host"
"$cli" reduce "$@" --verify "groups-$host/batch.json" --output "repeat-$host"
```

Use `host=web` for Chromium. The command reads and validates both
original sweeps, then runs up to `--batch-limit` seed pairs in ascending
numeric order. Choose 1–4. Each selected pair runs one full trial per
build, one exact replay per build and four setup probes. At most
three selected ticks per seed contribute images. By default a batch does no
deletion search. To shorten a representative, replace `--batch-limit 4`
with `--seed 0 --attempts 4` and use a fresh output directory.

Read `batch.json` and follow each record's relative receipt path to its
own PNGs and diagnosis. For a failure, the grouping key combines the
hash of the public timeline fields at the first selected tick outside
policy with its exact pixel signature. That signature includes the
source tick, action, renderer, mask and tolerance policy, size, changed
count and included image and diff hashes. Two seeds can match here
and differ later. A match makes no claim about the cause.

* `matched_groups` lists signatures seen at least twice and their
  lowest checked seed as a representative.
* `unique_failures` lists signatures seen once across a complete batch.
  A partial batch instead lists `provisional_singletons` and `unchecked`
  seeds under status `inconclusive_budget`.
* `no_failure` lists checked seeds without a change outside policy.
  Per-seed statuses distinguish equal, masked and tolerated results.
  Invalid evidence, public drift or a renderer mismatch aborts the
  batch without publishing partial files.

Use the same mask, tolerances, budget, builds and adapter to verify a
batch. Verification checks each selected receipt and image and repeats
the selected trials. The CLI never reads private replay traces from the
original sweeps. Exit 0 indicates a completed command. Inspect status,
coverage and failure groups before accepting a build.

Run `python3 tools/cli/test_sweep_batch.py` for the independent fixture.
The color change groups seeds 0 and 2 at tick 2. Seed 5 changes at tick
3 and forms a separate signature. Seed 3 matches. A fresh sweep after
repair matches on all four seeds.

## Reduce one representative per group

Reuse the previous four-seed recordings. Add a shared group budget to
the batch arguments. The group budget is additional to the initial seed
diagnoses and covers all reduction pairs, including confirmations.

```sh
set -- --visual-only --batch-limit 4 --group-budget 7 --preset medium \
  --allow-tuning --sweeps "old/sweep-$host" "new/sweep-$host" \
  --roots old new --suite "$suite" --adapter "$adapter"
"$cli" reduce "$@" --output "short-groups-$host"
"$cli" reduce "$@" --verify "short-groups-$host/batch.json" \
  --output "check-groups-$host"
```

Read `batch.json` under `reductions.groups`. Groups with more observed
seeds go first. The lowest seed represents each group and breaks ties
between equal-sized groups. Provisional singletons from a partial seed
batch participate in the same order. Each entry gives the group
signature, seeds, representative, cost and one of three states.

* `reduced` means a shorter subsequence reproduced the signature.
* `verified` means the fresh source and confirmation agreed and the
  original sequence was retained. Check `shortest_verified` to distinguish
  a completed search from an exhausted deletion budget.
* `unexamined` means fewer than two group pairs remained. The original
  seed diagnosis is still available. No reduction was attempted.

Set `--group-budget` from 0 to 40. For each representative the reducer
reserves a full source pair and a confirmation pair, then allows up to
eight shorter pairs from the remaining budget. Unused pairs carry over.
Each pair includes record and replay for both builds. Each started
representative also runs four setup probes outside the paired trial
count. `reductions.total_paired_trials` includes seed diagnoses and
representative searches. `search_complete` concerns observed groups
only. Check the top-level `status` separately for seed coverage.

For the color fixture, seed 0 represents seeds 0 and 2. It keeps ordinary
input 0 and costs three pairs. Seed 5 keeps ordinary input 1 and costs
four. With the four seed diagnoses this costs eleven pairs. Repaired
builds have no failure groups and spend no group pairs.

Keep the `group-<seed>` folders beside the seed folders for verification.
Each contains the selected PNGs and a reduction receipt. Rechecking
repeats the deterministic allocation and compares each receipt with
fresh output. Only the representative undergoes deletion. A shared
signature says nothing about a shared cause or the shortest sequence
for any other member. Run `python3 tools/cli/test_sweep_batch.py` for
both builds and renderer hosts.
