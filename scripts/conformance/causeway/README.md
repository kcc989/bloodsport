# Causeway

A headless application moves a dynamic ball across a 40 m deck
and back. The application owns the 60 Hz clock, five geometry chunks,
two resident tiles, speed policy and body handles. The native build uses
`physics`, `bloodsport.nav` and `assets`. The installer checks that
`bloodshot` is their sole additional package and that only the solver and
navigation have FFI access. Two optional steering files accompany native
navigation sources. This path installs no browser package or npm dependencies.

## Install and run

Use Linux x86-64 with the [Blood toolchain prerequisites](../../../README.md#run-the-first-example),
GNU coreutils, a C++17 compiler, GNU ar and nm, Rust and Cargo. The native Python driver uses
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
files before and after running the example. Each native build compares service
names with the FFI lists and static archives, including functions this
app leaves unused. This checks names only. The native build runs Blood checks
and tests inside a disposable staging directory. To change the policy, edit
`app/main.blood` in the exported project, then rebuild locally.

```sh
export PATH="$PWD/.tools/blood:/usr/lib/llvm-19/bin:$PATH"
(cd ../my-causeway && ./build.sh && python3 run.py --check)
```

## Compare with Chromium

For an independent two-target project, add Node and npm, Python Playwright,
Chromium with WebAssembly Promise Integration (JSPI), and Rust's
`wasm32-unknown-unknown` target. Use `CHROMIUM` to override
`/usr/bin/chromium`. The optional build adds one package, `nav_web`.
From the repository root, choose a fresh destination.

```sh
rustup target add wasm32-unknown-unknown
scripts/conformance/causeway/install.sh ../paired-causeway --web
python3 ../paired-causeway/browser.py --soak 500 > ../paired-causeway/soak.json
```

The [browser builder](build-web.sh) compiles the same Blood loop with the
[browser adapter](browser.blood.in) and swaps the Detour service declaration
in a temporary copy. It installs locked Recast JS 0.44.0 and builds the
Rapier WASM solver. After editing the application, run `./build.sh`,
`./build-web.sh` and `python3 browser.py` inside the external project with
Blood on PATH.

The [test server](browser.py) listens on loopback. [The host](trip.mjs)
requests five BSC1 files concurrently, then joins them in manifest order.
A superseded delivery and a bit flip must fail before a world opens. All
five chunks arrive before the first physics step. Only two baked tiles
stay live during travel.

At tick 40, the browser suspends the Blood call for one HTTP range per
tick. Each receipt records generation, tick, offset, requested length,
HTTP status and whether an exact range arrived. A well-formed reply can
still fail the catalog's generation or digest check. An earlier generation
is deliberately delivered after cancellation. A bad digest, a malformed
final Content-Range and a final 404 each preserve the original pace. The
simulation clock pauses while awaiting the host. This exercises real
asynchronous transport without promising uninterrupted wall-clock updates.

`browser.py` compares all eight columns of every tick with native output.
For missing and malformed responses it uses the native corrupt-file
fallback as the reference for movement and reservations. The soak checks
the default trace digest and receipts for every trip, refuses a tile swap
every tenth trip and verifies world and mesh retirement each time.
Every 25 trips it clears resource timing entries, requests garbage
collection and records JS heap usage, backing storage and WASM buffer
sizes in application, solver and Recast order. A fixed buffer size can
hide allocations inside the buffer. The samples exclude process RSS.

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
  verified replacement changes the speed. The native host reads both
  tiny files before the run. The application schedules range delivery, with no background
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

### Contact and geometry at the seams

With two-byte deliveries, the same ball went out and back in 731 ticks
with every subdivision count. All six swap ticks reported contact. The
table uses the final pose and contact flag at each tick. Below and above
are maximum excursions of the bottom of the sphere relative to the deck
plane. They do not sample intermediate solver poses.

| Substeps | Contact ticks | Longest gap (ticks) | Below (mm) | Above (mm) |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 731 | 0 | 5.35 | 0.00 |
| 2 | 695 | 11 | 4.52 | 40.51 |
| 3 | 685 | 8 | 1.61 | 23.41 |
| 4 | 658 | 10 | 1.50 | 34.51 |
| 5 | 662 | 11 | 1.45 | 39.02 |
| 6 | 664 | 10 | 1.40 | 33.81 |
| 7 | 668 | 9 | 1.37 | 29.18 |
| 8 | 660 | 10 | 1.35 | 31.81 |

In this fixture, increasing the number of subdivisions reduced the deepest
excursion below the plane. It did not consistently improve contact.
Rerun the browser check after changing the collider or the velocity policy.

### Sustained browser activity

At [a9b348f](https://github.com/kcc989/bloodsport/commit/a9b348f765e7cc5262a28710b452c733bbe0ed1a)
the paired install passed 165 Blood tests and 12 byte-identical trace
comparisons in Chromium 156.0.8078.79 and Linux x86-64. To repeat the longer
run from the checkout, use the paired install above followed by

```sh
python3 ../paired-causeway/browser.py --soak 1000 > ../paired-causeway/long.json
```

The additional 1,000 complete trips covered 731,000 ticks, 6,000 tile
window swaps and 100 extra refused trips. The command took 87 seconds.
The application, solver and Recast buffers stayed at 17, 19 and 1,024
WASM pages of 64 KiB each across 41 samples. The reported tile cache
peaked at 2,400 bytes per default trip. Post-collection JS heap went
from 2,997,488 to 3,115,512 bytes, peaking at 3,116,828. These observations
cover a short accelerated workload. They cannot establish leak freedom
or replace a 30-minute real-time test.
