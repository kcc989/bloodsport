# Debug an inbound train crossing

Build Harbour Line from the Rail starter. Its new rule protects a boundary
in **both** directions. Red must prevent a move from 5 to 6 or from 6 to 5.
The first implementation checks block 5 in both directions. The existing
outbound tests still pass. An inbound trip reveals the bug.

Follow [setup](README.md) for Blood, native tools and Pillow. From the
SDK checkout run the exercise with a fresh output folder.

```sh
cli="$PWD/tools/cli/bloodsport"
work=$(mktemp -d)
python3 tools/cli/rail/debug_trip.py "$work/Harbour"
cd "$work/Harbour"
```

The script uses CLI subprocesses and generated application files only.
It saves the actual command arguments and exit codes in `commands.json`.
Expected failures include the inbound assertion, an unknown stream
diagnostic and the fixed executable diverging from the original trace.
The script stops on any unexpected result. To investigate by hand, start
in the generated Harbour directory with the same `cli` variable.

## Find the first wrong move

```sh
"$cli" api --search bs_clock.advance --limit 1
"$cli" api --workspace bug --package rail --symbol rail.advance
"$cli" test --project bug --scenario inbound --on-failure repro
"$cli" inspect repro/trace.json --timeline --ticks 3:5 --select train.block --select signal.waits
"$cli" inspect repro/trace.json --ticks 4:5 --breakpoint '{"stream":"train.returning","values":[true]}' --select train.block
"$cli" replay repro/trace.json --project bug --from-tick 4
```

The test exits 1 at input 4. Open `before/timeline.html` or read
`stop.json`. The breakpoint predicate sees every observation even when
`--select` limits the printed streams. It includes the post-input snapshot.
At input 3 the train is returning at block 8. The next input gives it
300 ms with a red signal. At 100 ms per step it moves to 7, then 6, then
incorrectly to 5. Replaying from input 4 restores the preceding checkpoint
and reproduces this mistake. A matching replay confirms reproducibility.

## Verify the repair

```sh
cat repair.diff
"$cli" test --project fixed --isolated
"$cli" test --project fixed --scenario crossing
"$cli" test --project fixed --scenario inbound --evidence verified
"$cli" replay verified/trace.json --project fixed
```

The fix selects the departure block **inside** the simulation loop,
because direction can change between steps of a single input.
Compare `before/0004.png` and `after/0004.png`. The train now waits once
at 6 and moves to 5 on green. The exercise checks unchanged assertions,
input hashes and the first four recorded ticks. The fixed application must
reject the old trace at tick 4 and replay its own trace in full and from
the checkpoint. Only the application chooses how direction, signals,
time and snapshots work.
