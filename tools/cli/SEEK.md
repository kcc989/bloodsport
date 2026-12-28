# Explore a local application's legal actions

Use `seek` to compare short input histories or drive the same controls from
stdin. Begin with the [Night Rail prerequisites](rail/README.md) and a trusted
checkout with Blood on PATH. Pillow is optional unless you pass `--capture`.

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
- Each path starts a fresh native process and replays from initialization.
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
