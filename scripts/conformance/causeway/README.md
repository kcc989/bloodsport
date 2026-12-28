# Causeway

A native, headless application moves a dynamic ball across a 40 m deck
and back. The application owns the 60 Hz clock, five geometry chunks,
two resident tiles, speed policy and body handles. It needs only
`physics`, `bloodsport.nav` and `assets`. The installer checks that
`bloodshot` is their sole additional package and that only the solver and
navigation have FFI access.

## Install and run

Use Linux x86-64 with the [Blood toolchain prerequisites](../../../README.md#run-the-first-example),
GNU coreutils, a C++17 compiler, GNU ar and nm, Rust and Cargo. The Python driver uses
the standard library. The first build downloads locked Cargo dependencies
and Recast v1.6.0. To reuse a clean checkout, export `RECAST_SOURCE` with
its absolute path. Run from the repository root with a new destination.

```sh
scripts/conformance/causeway/install.sh ../my-causeway
python3 ../my-causeway/run.py --chunk 1 --substeps 4 --trace ../my-causeway/run.csv
python3 ../my-causeway/run.py --stress
```

The [installer](install.sh) exports a host kit from committed HEAD and
copies the application sources from the checkout. It audits the installed
files before and after running the example. Each build compares native service
names with the FFI lists and static archives, including functions this
app leaves unused. This checks names only. Each build runs Blood checks
and tests inside a disposable staging directory. To change the policy, edit
`app/main.blood` in the exported project, then rebuild locally.

```sh
export PATH="$PWD/.tools/blood:/usr/lib/llvm-19/bin:$PATH"
(cd ../my-causeway && ./build.sh && python3 run.py --check)
```

## What each budget controls

| Option | Default | Scope |
| --- | ---: | --- |
| `--budget` | 8 | Bytes the asset catalog can reserve. Each pace resource needs eight. |
| `--chunk` | 2 | Maximum replacement bytes supplied per tick, starting at tick 40. |
| `--recipe-bytes` | 448 | BSN2 assembly capacity for five 140-byte BSC1 files. |
| `--changes` | 2 | Maximum tile changes per live swap. Cold setup loads two tiles separately. |
| `--bodies` | 4 | One actor and two slabs, with a fourth body during publication. |
| `--substeps` | 2 | Equal physics subdivisions per tick, from 1 to 8. |

Try `python3 ../my-causeway/run.py --changes 1`. Expect exit 2 after
the rejected swap. The client removes the incoming body and verifies
that both original slabs and the prior corridor remain usable. It stops
at the first refusal. A body limit of three rejects staging before
insertion. These limits cover individual operations. They do not cap
total memory, solver time, temporary mesh storage or I/O.

## Read the trace

* [The host](run.py) generates five ordered, tagged quads and their CRCs
  in memory. [The client](main.blood) assembles one verified recipe,
  rasterizes only the initial two tiles and plans from measured body
  poses. Each swap retires one tile and rasterizes one. Re-entry repeats
  that work. All source geometry stays in memory. See
  [navigation windows](../../../packages/nav/README.md).
* One immutable box shape supplies all fixed instances. A new slab is
  staged before switching the mesh. The old corridor must become stale.
  The client retires the old slab and replans from the same actor. The
  caller sets horizontal velocity toward the next corner and preserves
  vertical solver velocity. This demonstrates straight segments and
  one reversal. The two services have no shared transaction.
* [The catalog](../../../packages/assets/CATALOG.md) verifies the original
  pace and its replacement against digests embedded in the app. It rejects
  a delayed response from an earlier generation. Only a completed,
  verified replacement changes the speed. Both tiny files are read before
  the run. The application schedules range delivery, with no background
  file watching.
* CSV rows pair the selected target and speed with the **post-step**
  position and end-of-step contact. A missing contact at a seam can occur
  while the route remains valid. Check the reported gap length separately
  from position continuity. The raw trace digest is a same-build replay
  check, with no cross-platform determinism guarantee.

The `--check` path repeats the trace, rejects damaged navigation and initial
pace data, tests insufficient capacities and keeps the old speed after a
corrupt replacement. `--stress` also runs 100 replays, 100 refused swaps
and all 128 combinations of range sizes, substep counts and replacement
validity. This exercise checks repeated teardown through the public APIs.
It does not measure allocator residency or replace a long soak.

## Observed on Linux

In the [recorded run](../../../docs/VALIDATION.md#recorded-runs), all six
swap ticks reported contact. Across the whole trip, 695 of 731 ticks did.
The two longest gaps lasted 11 ticks each, starting near 16 m and 8 m on
the return leg. The center reached 0.291 m above the deck for a 0.25 m
radius. The corridor remained usable. This example tests caller-managed
residency and rollback. A character requiring continuous ground support
would need a separate seam and contact policy.
