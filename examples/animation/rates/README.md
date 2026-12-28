# Caller-selected visual sampling rates

The app decides which instances merit exact skeletal evaluation. Nearby
characters or attachments that need accurate joint transforms can stay on
`animation.sample_skin`. For distant instances, `animation.bake_palettes`
builds an optional immutable table once per clip. All instances can read
it independently. The table owns its memory and contains no world state,
visibility list, playback cursor or job scheduler.

## Reproduce

Use Linux, Blood 0.0.25, Python 3, NumPy, Pillow, Playwright and Chromium
at `/usr/bin/chromium`. Supply the local [pinned CC0 Knight](../playback/README.md)
as `target/Knight.glb` and run from the checkout.

```sh
examples/animation/rates.sh
```

The [runner](../rates.sh) uses the same [derived fixture](../../rig-view/FRAMES.md)
as the continuous playback example. Kay Lousberg's KayKit Adventurers
[Knight](../../rig-view/CHARACTER.md) has 41 joints, 3,716 vertices and
a 0.8 second Running_A loop. The fixture adds two animated morph targets.
The build installs and audits assets, animation and their Bloodshot dependency
from committed sources, then checks, tests and builds an external app.
The script requires a local input and never requests the original model.

## Using the table

1. Allocate one world scratch transform per node. Call
   `animation.bake_palettes(skin,duration,intervals,max_entries,mut world)`.
   Include both endpoints when budgeting. The required transform count is
   `(intervals+1)*skin.joints.len()`. This example uses 48 intervals and
   2,009 transforms, or 96,432 bytes of transform data. The loader and
   table construction took 2.16 ms native and 35.63 ms WASM on one run.
2. Supply the current **clip-local** seconds and a stride to
   `animation.palette_at(table,seconds,stride,mut palette)`. The output
   needs one transform per joint. Stride must divide the interval count.
   On this 60 Hz table, strides 1, 2 and 4 select 60, 30 and 15 Hz
   endpoints. Every call interpolates at the requested time. Striding
   through a fixed table does not reduce its memory or interpolation work.
   Bake fewer intervals when only one lower rate is needed.
3. The [app](sample.blood.in) uses stride 0 as its own exact-path sentinel.
   The mixed benchmark cycles through exact, 60, 30 and 15 Hz slots.
   A production caller could assign the same choices from projected size
   or importance. The package imposes no distance thresholds.
4. Advance event and motion clocks at the original times. Here
   `marker_span` and `node_motion` process one forward segment or a single
   wrap, explicitly splitting at the seam. Node 49 is the authored root
   under a parent. The delta is parent-local. The app measures it and
   never reapplies it to the mesh. Morph weights are sampled exactly too.
   For multiple wraps or reverse motion the caller must provide the
   corresponding monotone segments.

## Cost and error

The runners alternate three policies over the same 110 frames at 60 Hz.
Each rig has its own phase. After ten warmups, the table reports p50,
p95 and p99 in milliseconds over 100 calls. Each timed call includes FFI,
timeline work, weight sampling, skeletal evaluation and packing the
41 affine joint rows per instance. The app asserts zero Blood heap
allocations. Deformation, GPU transfer, drawing and presentation are
excluded. WASM capacity stayed at 2,752,512 bytes during measurement.

| Instances | Policy | Native p50 / p95 / p99 | Chromium WASM p50 / p95 / p99 |
| ---: | --- | ---: | ---: |
| 50 | Exact | 0.366 / 0.466 / 0.533 | 0.475 / 0.670 / 3.660 |
| 50 | 30 Hz | 0.032 / 0.037 / 0.089 | 0.045 / 0.075 / 2.445 |
| 50 | Mixed | 0.115 / 0.193 / 0.254 | 0.150 / 0.385 / 4.155 |
| 200 | Exact | 1.451 / 1.786 / 1.935 | 1.780 / 2.005 / 2.070 |
| 200 | 30 Hz | 0.114 / 0.176 / 0.252 | 0.160 / 0.240 / 0.335 |
| 200 | Mixed | 0.450 / 0.527 / 0.600 | 0.575 / 0.700 / 0.745 |

The 50-rig browser p99 was noisy and mixed sampling had the highest tail.
Use these short runs for comparison on this host. They cannot predict a
hardware rendering budget.

A separate CPU check deforms all vertices at 97 instants spaced 1/120 s
apart. Position errors are Euclidean distances from exact skinning in model
units. Step error is the maximum difference in per-vertex displacement
between consecutive samples. Every path returned to its first pose exactly.

| Visual rate | RMS position error | Peak position error | Peak step error |
| ---: | ---: | ---: | ---: |
| 60 Hz | 0.000337 | 0.005137 | 0.005137 |
| 30 Hz | 0.001382 | 0.020242 | 0.015220 |
| 15 Hz | 0.008115 | 0.066333 | 0.023353 |

An immediate 60 to 15 Hz switch differed by up to 0.066333 units.
Waiting for the next shared boundary eliminated this jump in the test
and can delay the change by up to 1/15 s. Affine interpolation can shear
or become singular during large rotations. Keep exact sampling for those
clips. Step tracks are rejected during baking. This test measures positions,
not shading-frame or screen-space error.

[Native checks](bench.py) independently interpolate source root heights and
verify four authored marker IDs, including a seam marker. Motion, event and
weight outputs matched across policies on every call. [Chromium](bench.js)
compares complete final batches and every seventh deformed pose with native
results, including off-grid times. Maximum observed difference was zero.
