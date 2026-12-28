# Route requests with caller-defined utility

This standalone Blood program depends only on `bs_action`. Its input is
a JSON array of decision requests. Each request carries the current tick
and a batch of station readings. From the checkout root, with Blood 0.0.25
and its native toolchain on PATH, run

```sh
python3 examples/custom-world/routing/run.py <<'JSON'
[
  {"now":10,"readings":[
    {"station":8,"tick":10,"free":2,"delay":14},
    {"station":7,"tick":10,"free":1,"delay":9}
  ]},
  {"now":13,"readings":[{"station":8,"tick":10,"free":2,"delay":14}]}
]
JSON
```

The runner builds a temporary two-package workspace, checks and tests it,
then exercises the native executable before forwarding stdin. The first
request returns station 7 with score −4. Both readings tie and the smaller
key wins. At tick 13 the only reading is stale. The output contains null
station and score values and reports a switch back to waiting.

The [policy](policy.blood.in) accepts readings no more than two ticks
old, excludes full stations and scores each remaining station as five times
its free slots minus delay. A decision with an eligible station enters
routing mode. No eligible station returns the system to waiting.
`changed_mode` records mode changes even though successive routing decisions
can independently select different stations. The application chooses when
to evaluate, the eligibility rules and how to use the winning key.

## Audit decisions under different policies

The [shared policy](policy.blood.in) also powers the CLI's `decisions`
template. The basic reader uses fixed weights. The separate
[trace entry point](trace.blood.in) records an explicit policy per request
and keeps its own snapshot. Try it outside the checkout.

```sh
cli="$PWD/tools/cli/bloodsport"
proof=$(mktemp -d)
app="$proof/router"
"$cli" new "$app" --template decisions
"$cli" schema inputs --project "$app"
"$cli" test --project "$app" --isolated --scenario weights \
  --record "$proof/run.json" --on-failure "$proof/failure"
"$cli" inspect "$proof/run.json" --stream routing.evaluations --ticks 0:0
"$cli" inspect "$proof/run.json" --stream routing.choice
"$cli" replay "$proof/run.json" --project "$app" --isolated --from-tick 1
"$cli" bench --project "$app" --scenario weights --repeat 5
```

Edit `app/policy.blood` in the generated project to replace the scoring
function. Edit `scenarios.weights.inputs` in its `bloodsport.json` to vary
the test data. The top-level `inputs` array is the separate default for
`run`. Each audit entry matches the reading at the same array index.
Reasons are eligible, full, stale or future. The score is
`capacity_weight × free − delay_weight × delay`. Up to 256 readings per
request and nonnegative weights through 1,000,000 fit the numeric bounds.

Inputs 0 and 1 have identical readings. Raising the capacity weight from
5 to 6 changes the winner from station 7 to 8 while staying in routing
mode. Input 2 has only stale data. Input 3 restores eligibility at the
age limit. The snapshot stores the last decision and processed count.
Replay checks every recorded stream, including rejected observations.

For a negative test, change only the second input's capacity weight to 5
in the named scenario. Run the test again with fresh output paths. The
timeline should flag `routing.choice` at input 1. A successful replay of
the failing trace confirms reproducibility. Restore the original policy
or evaluate the expected behavior independently before accepting changes.
