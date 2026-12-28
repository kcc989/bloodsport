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

The [application](main.blood.in) accepts readings no more than two ticks
old, excludes full stations and scores each remaining station as five times
its free slots minus delay. A decision with an eligible station enters
routing mode. No eligible station returns the system to waiting.
`changed_mode` records mode changes even though successive routing decisions
can independently select different stations. The application chooses when
to evaluate, the eligibility rules and how to use the winning key.
