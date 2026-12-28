# Explore a local application's legal actions

Use `seek` to compare short input histories or drive the same controls from
stdin. Begin with the [Night Rail prerequisites](rail/README.md) and a trusted
checkout with Blood on PATH. No Python package is necessary.

```sh
cli="$PWD/tools/cli/bloodsport"
cd "$(mktemp -d)"
"$cli" new rail --template rail
"$cli" describe --project rail
"$cli" test --project rail --isolated
"$cli" seek --project rail --isolated --objective turnaround --steps 5 --budget 64 \
  --policy first --policy uniform --policy breadth --seed 3 --seed 5 --capture --output sweep
"$cli" seek --project rail --isolated --objective turnaround --replay sweep/4 --output verified
"$cli" seek --project rail --isolated --objective turnaround --actions sweep/4/actions.json --output scripted
```

Open `sweep/index.html` locally. Each policy runs once per seed, in argument
order. In this example the two breadth-first runs reach the return trip after
one signal wait. They take 45 and 42 path attempts respectively. Both use
`approach → approach → clear → cruise → cruise`. The single-path policies miss
within five inputs. A miss only describes the attempted histories.

## Give one command at a time

```sh
"$cli" seek --project rail --isolated --objective signal --interactive --output operator
```

Read the JSON lines on stdout. After `ready`, each `choose` lists legal names.
Send `{"action":"approach"}` on stdin, read `observed` and wait for the next
`choose`. Send the same line again to reach the signal. To finish early after
at least one input, reply with `{"stop":true}`. Lines are limited to 1024 bytes.
A script can instead supply a JSON array of names with `--actions`. Illegal
commands and trailing actions past a terminal step or goal are errors.
Use a fresh output directory for every invocation. A `finished` record and
exit status 0 mean at least one run succeeded. A completed miss exits 1 and
still writes evidence. Errors exit nonzero without a finished record.

## Register a trusted v2 application

Add a `search` object to `bloodsport.json`. The [Rail registration](rail/project.json)
and [Blood controls](rail/world.blood.in) give a complete example. An unrelated
queue can use this registration inside its project file.

```json
{
  "search": {
    "protocol": "bloodsport.search.1",
    "initial": ["submit"],
    "legal": "available",
    "observe": ["queue.released"],
    "actions": {
      "submit": {"advance": 1, "delays": [3]},
      "wait": {"advance": 1, "delays": []}
    },
    "objectives": {"release": [{"stream": "queue.released", "values": [[3]]}]}
  }
}
```

Register `available` in `trace_schema.streams` as an array event with
`per_tick: true`. Emit the distinct legal names for the next input on every
step, including an empty array at termination. The queue offers `["wait"]`
while it has pending deadlines. See [the external queue test](test_seek.py).
Map up to 32 names to inputs the app accepts. Select up to 32 public streams.
Each objective combines up to 32 scenario assertions on the current step.
All must pass together. Use `values` for ordered occurrences (one array event
needs an outer array), or `within` for an inclusive range on one numeric value.

The controller sees legal names, named actions and selected observations.
The adapter processes the full local trace for validation. Keep secrets out
of all public values and any images you opt to export. The CLI executes the
trusted project locally. Isolation stages sources for building and provides
no security sandbox. There is no server or remote execution endpoint.

## Read and reproduce results

- `first` follows the first legal name. `uniform` takes the lowest SHA-256 rank
  of the protocol, seed, path and candidate name. `breadth` (default) explores
  every sibling in rank order before going deeper. The unsigned 64-bit seed
  defaults to 0 and affects ordering only. The app owns its initialization.
- By default, each path starts a fresh native process and replays from initialization.
  Public prefixes must remain stable. The last attempted or successful path
  runs again for verification. `report.json` records the binary and registration
  hashes, path attempts (`transitions`) and total inputs excluding final replay.
  Compare input counts when policies use different path lengths.
- Defaults are 8 steps and 64 path attempts per run. Limits are 32 steps
  within the project limit, 128 attempts per run, 8 unique policy/seed pairs
  and 512 total budgeted attempts. Each invocation of the built program has a
  3-second timeout. Output over 16 MiB is rejected before parsing. Each public
  observation step has a 16 KiB limit.
- Each numbered folder includes `trials.json` with the last public step for
  every path, `actions.json`, `trace.json`, assertions, a timeline and file
  digests. Optional indexed PNGs cover the verified path only. `--replay`
  checks the stored trace digest and compares names, observations, legal
  choices, goal results and registration hash. Raise `--steps` for longer paths.
  This verifies public behavior only. Compare images separately and use
  regular snapshot replay for internal state. Manifest hashes detect changes
  against a trusted reference and do not authenticate an unknown bundle.

## Compare fresh and checkpointed exploration

Use a trusted Linux development environment with the [native physics tools](REWIND.md).
These commands build a Blood application and Rapier library. They exercise the
native physics ABI without a window or GPU. No browser or server is needed.

```sh
cli="$PWD/tools/cli/bloodsport"
cd "$(mktemp -d)"
"$cli" new launch --template physics
"$cli" build --project launch --target native --output native
"$cli" seek --project launch --build native --objective ascent --steps 12 \
  --seed 3 --seed 5 --output fresh
"$cli" seek --project launch --build native --objective ascent --steps 12 \
  --seed 3 --seed 5 --checkpoint --output branches
for i in 0 1; do
  cmp fresh/$i/trials.json branches/$i/trials.json
  cmp fresh/$i/trace.json branches/$i/trace.json
done
"$cli" seek --project launch --build native --objective ascent \
  --checkpoint --replay branches/0 --output verified
```

The generated project owns `search.actions`, `observe`, `choices` and
`objectives` in `bloodsport.json`. Each choice has a `when` assertion on a
public measurement and a list of legal `names`. The first match wins. With
no match the host offers `initial`. The example offers Space near the floor
and two time intervals during ascent. Edit the registration for a different
experiment. Rebuild after changing Blood or solver sources. Select the correct
trusted binary explicitly with `--build`. The CLI records its digest but
cannot establish which sources produced it. Native search omits images.

For a v2 stdio app, declare `search.checkpoint` equal to the snapshot schema
your app emits and restores. Add `--checkpoint` to the Night Rail commands
above. The app still supplies the legal names after each input. You can use
interactive control, scripted commands and replay in either mode.

The runner stores opaque saves per attempted path for one policy and seed.
For a physics project it verifies the digest over path, registration, binary,
driver and save bytes before reuse. A child restores the parent and executes one command. Each
cached envelope is limited to 2 MiB and the run to 16 MiB of encoded saves.
Rapier bytes are limited to 1 MiB. The stdio adapter checks restored state
hashes. The solver checks its own save format and integrity. Rejecting a save
aborts the run. This cache never imports a save from an evidence folder. A
separate full replay from initialization checks the selected public history
before export. Policies never receive save bytes. Equal seeded ranks break
ties by ascending action name. The first policy preserves application order.

Read `report.json` → `measurements` per run. The timer covers the search,
including process startup, restore and shutdown. Interactive waits are included.
It excludes compilation, verification replay and evidence writing. Process
counts cover search workers only. Verification adds one fresh process per run.
`distinct_public_steps` counts distinct observed rows including input index,
legal names and objective status. Two hidden states may share the same row.
No histories are pruned on this basis.

Run `python3 tools/cli/test_seek_checkpoint.py` from the SDK checkout for a
paired three-repeat benchmark with alternating order. It compares every public
trial, selected trace, action sequence and assertion file (including Rail PNG
digests). It also forces tied ranks and tests incompatible, changed and
oversized saves. Run [the rewind exercise](REWIND.md) for corrupt solver bytes
and cross-build rejection. The updated native driver's digest invalidates
older driver-bound rewind files. Retain the matching checkout for those saves.
