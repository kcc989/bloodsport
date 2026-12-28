# Night Rail

[Drive the shuttle in SDL or Chromium and replay a take](PANEL.md).

Build an independent Blood workspace and inspect a six-input trip. The app
controls the signal, advances its own clock and paints each frame in Blood.
This example runs offline on the CPU. Each image represents one input.
It measures neither browser presentation nor display cadence.
[Try the named controls](../SEEK.md) to reach a signal or compare routes.
The v2 observation schema adds `controls.legal` after each input.


From the SDK checkout, use the pinned Blood release and a Python environment
with Pillow for PNG output. Bootstrap verifies the release archive against
the checked-in hashes. See the [SDK guide](../../../docs/SDK.md) for host
toolchain requirements. The CLI resides in the checkout.

```sh
./scripts/bootstrap.sh
export PATH="$PWD/.tools/blood:$PATH"
cli="$PWD/tools/cli/bloodsport"
work=$(mktemp -d)
cd "$work"
python3 -m venv env
. env/bin/activate
python -m pip install Pillow==13.0.0
"$cli" api --search bs_clock.advance --limit 1
"$cli" api --examples --package bs_clock
"$cli" new rail --template rail
"$cli" api --workspace rail --package rail --symbol rail.advance
"$cli" schema inputs --project rail
"$cli" doctor --project rail
"$cli" check --project rail --isolated
"$cli" test --project rail --isolated
"$cli" run --project rail --record run.json
"$cli" test --project rail --isolated --scenario crossing --evidence trip
"$cli" inspect trip/trace.json --stream train.block
"$cli" replay trip/trace.json --project rail --isolated --from-tick 3
"$cli" build --project rail --isolated --target native --output bin
"$cli" replay run.json --adapter bin/night-rail
```

Open `trip/timeline.html` locally. The blocks should be 0, 3, 5, 6, 10, 11.
Input 2 arrives at a red signal and waits for two simulation steps. At input
4 the app drops two excess steps. Input 5 includes the first return step.
Replay from input 3 restores the snapshot after input 2 and checks three inputs.
The standalone binary reads a headless protocol request from stdin. Use the
CLI as shown above to supply one. Isolation stages registered sources for
a clean build. Only run trusted projects.

## Change the application

Edit `rail/app/world.blood` for state, signal rules and the four-step catch-up
limit. The driver in `app/main.blood` accepts 1–64 inputs per run, restores
the app's versioned snapshot and emits observations once per input. Change
the snapshot version when changing its meaning. To try a different schedule
without editing code, pass a JSON array with `--inputs` on `run`.

```sh
printf '%s\n' '[{"elapsed_ms":350,"green":false}]' > drive.json
"$cli" run --project rail --inputs drive.json --live train.block
```

For a diagnostic exercise set `scenarios.crossing.inputs[3].green` to
`false` in `rail/bloodsport.json`. Keep the assertions unchanged.

```sh
"$cli" test --project rail --scenario crossing --on-failure bad
"$cli" replay bad/trace.json --project rail
```

The first command should exit 1 with a block mismatch at tick 3. Inspect
`bad/timeline.html` and `bad/0003.png`. Successful replay of that trace
confirms the failed trip is repeatable. Re-run the scenario to evaluate
the assertions. Choose fresh output names each time.

## Register another indexed framebuffer

Copy the `indexed_frame` descriptor in [project.json](project.json). Set
`stream` to a per-input array event, `size` to width and height,
`palette` to 1–256 six-digit RGB strings and `scale` to 1–16. Emit exactly
one row-major array of zero-based indices per input like `app/draw.blood`.
Dimensions are bounded to 1024 per axis and 4,194,304 scaled pixels.
The timeline uses nearest-neighbor PNGs and stores file hashes in
`checks.json`. The raw trace retains every index. Project replay compares
the descriptor, snapshots and streams. Binary-only replay has no project
descriptor to compare. Use short sequences because JSON pixel arrays
can be large. Pillow is needed only for image evidence here.

From the checkout, `python3 tools/cli/test_rail.py` exercises discovery,
external builds, decoded signal colors, changed inputs and palette drift.
