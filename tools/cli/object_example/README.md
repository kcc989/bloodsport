# Inspect a public object and replay a preset

Use the trusted graphics starter outside the checkout. The native adapter
executes the Blood shared library and captures offscreen wgpu-native
readback. The Chromium adapter loads the WASM build from a local route
and captures only the canvas. Neither starts a listening server. Follow
the [graphics prerequisites](../README.md) including Clang 19, Pillow,
wgpu-native v29.0.1.1 and Playwright Chromium.

Run from the SDK root. The adapters expect these project and build names
relative to the current directory.

```sh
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
  to detect drift. These checksums exclude rendered pixels and provide
  no authentication.
* Omit `--private-traces` to discard raw inputs, snapshots and unselected
  telemetry. Enable it for direct replay of numbered local traces.
  Keep those files private. MCP remains read-only.

Run `python3 tools/cli/test_sweep.py` from the SDK checkout for the
external build, capture, replay, stale receipt and privacy checks.
