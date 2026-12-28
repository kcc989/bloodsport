# Crossing

Crossing defaults to **50 animated characters and 50 dynamic bodies in the same
frame**. The [200-body comparison](#compare-200-bodies) keeps physics
fixed while varying visible work and animation detail. The application owns
a 60 Hz clock, runner storage, gravity, lane speeds and a tracking camera.
The host kit supplies `physics`, `assets`, `animation`, `gfx`, the shared
Bloodshot core, Rapier and the lit WebGPU adapter. The build checks this
exact dependency set and audits the installation. There is no world,
scheduler or entity package in the project.

## One-command comparison

On Linux, use the [prerequisites below](#reproduce-on-linux) with Blood
on PATH. For a short software check, run from the repository root.

```sh
python3 scripts/conformance/crowd/suite.py ../crossing-preview
```

On Apple Silicon, follow the [hardware setup](#apple-silicon-hardware-run)
and run `scripts/conformance/crowd/apple.sh ../crossing-apple reference`.
Both commands need a new output directory. The Linux run uses 12 measured
frames per mode at 720p on SwiftShader to check the workflow. The Apple
path requests 600 per mode at 1440p on a non-fallback Apple WebGPU adapter.

Open `summary.md` in the output directory. The script checks that the
isolated CPU and browser runs use the same compiled artifacts. It compares
the final solver bytes, the exact data sent to the GPU and both captures
across the four read strategies.
Use **Browser simulation** for the 4 ms target and **Synchronized** to
inspect total measured latency. This includes waiting for timestamp
readback and cannot establish display FPS. **GPU passes** takes the p95
after adding skin, shadow and color times within each frame. CPU submission
can overlap GPU execution. Do not add these columns. Inspect
`measurement/bulk/report.json` for per-frame solver calls, allocation
requests and WASM growth.

## Reproduce on Linux

Use Debian x86-64 with Blood 0.0.25, Node 22+, Chromium at
`/usr/bin/chromium`, Python 3.12, NumPy 2.3.5, Pillow 13.0.0 and Playwright
1.62.0. Install Rust with the `wasm32-unknown-unknown` target. The recorded
run used Rust 1.101.0. Use the [Blood and LLVM prerequisites](../../../README.md).
No native GPU SDK is needed. Start in the repository root.

```sh
scripts/bootstrap.sh
export PATH="$PWD/.tools/blood:$PATH"
export VK_ICD_FILENAMES=/usr/lib/chromium/vk_swiftshader_icd.json
work=$(mktemp -d)
demo=scripts/conformance/crowd
python3 "$demo/build.py" "$work/project"
node "$demo/verify.mjs" "$work/project"
python3 "$demo/repeat.py" "$work/project" "$work/cpu.json"
python3 "$demo/run.py" "$work/project" "$work/results" --frames 30 --mode compare --quality reference
```

Use a new destination for each build or measurement. The SDK comes from
committed HEAD. The application sources and instrumentation come from the
working tree. The build hashes all web artifacts and stores the SDK revision
and archive digest in `build.json`. The runner verifies these inputs, starts
a loopback server, requires the requested backend and saves `report.json`,
`state.bin`, `start.png` and `end.png` per mode. Compare runs scalar, spatial, bulk and
vectors. It requires identical saves, GPU inputs and decoded pixels at each
endpoint before writing `comparison.json`. Apple GPUs get a small
[pixel allowance](#pixel-differences-on-apple-gpus). Use `--mode scalar` (default),
`--mode spatial`, `--mode vectors` or `--mode bulk` for a single run. Frame counts from 3 to 1,100 are supported with a
ten-minute browser limit. A short run checks functionality only.

The [existing importer](../../../examples/rig-view/knight.py) downloads the
[CC0 KayKit Knight](../../../examples/rig-view/CHARACTER.md) at upstream
revision `672074b73ba276876a19e8816ecdc5241817ab47` and verifies its digest.
It caches the original under `target/`. No character is bundled in the kit.
The [rig-view application](../../../examples/rig-view/main.blood) supplies
its existing loader and pose batch. Each of 50 instances uses 3,716 vertices,
4,148 triangles, a 41-joint palette and the same 1024² atlas. The 0.8-second
Running_A loop uses 120 cached poses with staggered phases. The benchmark
includes palette assembly and compute skinning. Clip decoding and baking
happen at startup.

## Compare 200 bodies

Use the build from the Linux instructions above. Run this separately from
other GPU work. Each of three fresh Chromium sessions renders 12 warmup
frames, the measured frames and a final untimed capture. Use a new output
directory. The default software path can take several minutes.

```sh
node "$demo/select.mjs" "$work/project"
python3 "$demo/run.py" "$work/project" "$work/selection" --mode bulk --selection --quality reference --frames 60
python3 "$demo/test_report.py"
```

For a short correctness check choose `--quality preview --frames 3`.
For a local Apple GPU use the [hardware prerequisites](#apple-silicon-hardware-run)
and add `--apple` to the Python command. The three scenes share one
application build, a 200-instance GPU capacity and one textured mesh.
They use **one Rapier world per run**, with a single floor, 200 dynamic
balls and 200 contact checks per tick. A solver-owned gather copies 600
floats per tick, for 202 solver calls including step and read. All runners
move even when invisible. The only collisions in this test are floor
contacts. It does not stress crowd collisions or avoidance.

The first group occupies the original ten lanes with five rows. Three
additional groups start 100, 200 and 300 simulation units to the side.
The source order interleaves groups. The camera follows the first group.
This deliberately sparse setup measures the effect of discarding work.
It cannot predict the cost of rendering 200 on-screen characters.

| Policy | Visibility and pose work per frame | Render input |
| --- | --- | --- |
| `all` | Sample and submit all 200 palettes | 393,776 bytes |
| `compact` | `gfx.compact_visible` retains 50 IDs in stable order, considering camera and shadow bounds. Sample those 50 at full rate. | 98,576 bytes |
| `tiered` | Same 50 IDs. The two far rows use every fourth palette sample, interpolating at 60 Hz. The nearer 30 use full rate. | 98,576 bytes |

[Application code](selection.blood) bakes a 0.8 s loop once with
`animation.bake_palettes`. At runtime `animation.palette_at` selects from
48 intervals and the application folds the current solver position into
each result. These are visual transforms only. The lower-rate policy
reduces temporal detail and still writes every joint. It can incur extra
interpolation work. It never retimes the solver or changes its data.

The [Node check](select.mjs) compares all retained palettes against their
original rows over two loops. It also uses the rig viewer's CPU skinning
path to check the spatial bound and measure vertex error at every phase
for one far-row runner. Errors use rendered world units after the 0.21
scale. The bound applies to this fixed mesh and clip only.

Each run writes its report, two PNGs and solver save. The parent
`selection.json` is written only after identical solver saves across all
three policies, and exact matches between `all` and `compact` for decoded
RGB and for the GPU data of the visible characters at both endpoints. On
Apple GPUs the pixels have an [allowance](#pixel-differences-on-apple-gpus).
The GPU data and pixels of `tiered` must differ. The file records how many
pixels changed.
The report separates step, body reads, visibility, pose, command submission,
three timestamped WebGPU passes and synchronized wall time. The simulation
timer includes animation preparation. Only the endpoint frames are captured.
Quantiles refer to individual stages and cannot be added together.

### Measurements for 200 bodies

The [browser report](selection.json) and [CPU skinning check](palette-error.json)
use [6c9bcb9](https://github.com/kcc989/bloodsport/commit/6c9bcb983ba3eda47bc6859b0123623b447a8b47).
Debian 13 x86-64, Blood 0.0.25 and Rust 1.101.0 release WASM, Chromium
156.0.8078.79 and SwiftShader software WebGPU. The 2560 × 1440 profile
used 1024² shadows. Each column is one run of 60 measured frames after
warmup. The suite and other local builds had finished before measurement.

| Stage, p95 ms | All 200 | Compact to 50 | Compact, far rows at 15 Hz |
| --- | ---: | ---: | ---: |
| Solver step | 1.955 | 3.410 | 2.955 |
| Gather, contacts and body reads | 0.210 | 0.235 | 0.145 |
| Select runners | 0.025 | 0.030 | 0.040 |
| Assemble palettes | 0.630 | 0.200 | 0.295 |
| Simulation including pose work | 2.685 | 3.565 | 4.850 |
| CPU encode and submit | 1.395 | 1.025 | 1.700 |
| WebGPU compute skinning | 168.451 | 61.911 | 55.106 |
| WebGPU shadows | 240.382 | 105.745 | 104.528 |
| WebGPU color | 1,096.863 | 768.229 | 871.615 |
| Synchronized wall time | 1,638.410 | 968.270 | 1,087.545 |

All final solver saves matched exactly. Each run made 1,016 Rust
allocation requests in the timed interval. There were no measured Blood
heap allocations, new GPU buffers or textures, or WASM memory growth.
These counts exclude JavaScript, driver internals and setup.

Compaction saved 295,200 upload bytes per frame. Both endpoint captures
matched the baseline exactly. Each of 4,800 retained palettes matched the
original source index over 96 ticks. The largest vertex radius sampled
across 48 phases was 0.498 rendered units or less, inside the 0.945 bound.

For the lower-rate policy, 1,440 far-row poses changed. Over 178,368
vertex comparisons the RMS difference was 0.001468 rendered units and
the peak was 0.013657. The two endpoint images differed from the baseline
at 27,113 and 27,156 pixels. These errors describe this clip and scale.
They do not measure planted-foot drift or attachment accuracy.

The compact full-rate case used less upload bandwidth and had the lowest
observed synchronized p95. The lower-rate interpolation did not improve
it. Even the unchanged solver step varied between runs. These single-run
timings cannot establish a stable speedup. All missed 16.67 ms on the
software backend. No native display timing or physical GPU result is implied.

## Fixed quality

| Preset | Color | Shadow map |
| --- | --- | --- |
| preview | 1280 × 720 | 512² |
| standard | 1920 × 1080 | 1024² |
| reference (default) | 2560 × 1440 | 1024² |
| fine | 2560 × 1440 | 2048² |

[Profiles](profiles.json) change only render dimensions and shadow resolution.
Mesh, pose cache, materials and simulation tick stay fixed. Compare timing
within one preset. Only the two 1440p configurations exercise the target size.

## Apple Silicon hardware run

Use a clean native arm64
shell on an Apple Silicon Mac, local Google Chrome with WebGPU timestamp
queries, Git, Node 22+, Xcode command line tools, Python 3.12, rustup and a current
stable Rust. Set up the Python environment once, then run from the root.

```sh
python3 -m venv .tools/crowd-venv
source .tools/crowd-venv/bin/activate
python3 -m pip install numpy==2.3.5 Pillow==13.0.0 playwright==1.62.0
rustup target add wasm32-unknown-unknown
scripts/conformance/crowd/apple.sh "$PWD/target/crowd-apple" reference
```

The script bootstraps the pinned Blood release, records the chip and
toolchain in `environment.txt`, and launches a visible Chrome window with
a fresh browser context. Keep it in the foreground. It records five Node runs in
`cpu.json`, collects 600 frames per mode
under `measurement/` and rejects non-Apple and fallback adapters. It never
sets SwiftShader flags. Check the chip name before comparing with the M4 Pro
target. Browser WebGPU timing precision may be reduced. This measures a
synchronized Chrome workload. Native Metal and display cadence require
separate tests. Results stay local.

### Pixel differences on Apple GPUs

The flat shading takes each normal from the screen derivatives of the
world position. On an M4 Pro these derivatives are not exactly repeatable
where triangles meet inside a character. A probe sent identical data to 16
fresh devices. Vertices and shadow maps always matched, but the first color
image differed at no more than a few hundred of 3,686,400 pixels, and a few
later images differed too. With a fixed normal in place of the derivatives every image
matched. A warm-up frame does not prevent this.

The runner therefore hashes the camera, vertices and joint matrices sent to
the GPU for both captures. These hashes must match exactly in all modes, on
every host. Captures must also match exactly on SwiftShader. On Apple GPUs
at most one pixel in 1,000 can differ from the scalar capture.
`comparison.json` records the counts in `pixels_from_scalar`.

The 200-body comparison hashes the camera and the visible characters only,
so `all` and `compact` must match exactly. Their captures differ by a steady
8,600 pixels at 1440p on the M4 Pro, and by none with a fixed normal. The
limit there is one pixel in 100. It catches gross errors only. Run the
comparison on SwiftShader for an exact pixel check.

## What is timed

* One Rapier 0.22.0 step advances 50 frictionless balls against one static
  floor. Every tick checks all 50 contacts and all forward distances. The
  application applies each body's displacement relative to nominal camera
  travel to all 41 joint translations. The separate Node test checks 1,200
  steps, 2,460,000 joint translations, invalid lengths and stale handles.
  There are no body-to-body collisions or ragdolls in this fixture.
* Browser wall time covers solver calls, pose assembly and command encoding
  in separate intervals. Simulation spans the first two intervals. Each
  solver import passes through a counting wrapper. The scalar path makes 201 calls
  per tick for one step, 50 contacts and 150 position components. Spatial
  takes 152 calls for one step, one snapshot, 50 contacts and 100 packed
  samples. The snapshot excludes the floor. Each collider sits at its
  body's origin, and the app checks owner IDs. This shortcut requires
  that layout. Bulk makes 52 calls for one step, 50 contacts and one
  position transfer. Vectors uses 126 calls including 75 packed reads.
  Four JS calls into Blood advance, read, assemble
  and place the poses.
  Setup and counter reads are separate.
* A timestamp query pair brackets each WebGPU pass. The runner resolves
  and maps six timestamps per frame before proceeding. Synchronized time
  includes submission, scheduling and readback. It cannot measure presented
  FPS. Percentiles use nearest rank. Column percentiles need not add up.
* Blood's heap counter is checked against allocations during loading. Only
  a separate copy of the installed Rust adapter uses [the instrumentation
  allocator](alloc.rs). It counts allocation, zeroed allocation and
  reallocation requests. WASM page growth is measured separately across
  both memories. WebGPU counts cover explicit buffer and texture creation.
  JS objects, driver allocations and memory residency remain unmeasured.

Run `python3 scripts/conformance/crowd/test_report.py` to recompute the
recorded percentiles and check rejection of missing data and a software
adapter in the Apple profile. This offline check requires the Python
dependencies above and no GPU.

## Software observations

[Raw measurements](swiftshader.json) use [3daeaed](https://github.com/kcc989/bloodsport/commit/3daeaedd562148a27f59c1edeb6e3d75b53f5d01),
Chromium 156.0.8078.79 and CPU-based SwiftShader under Linux. The runner
discarded 12 warmup frames and recorded 60 frames at 2560 × 1440 with
1024² shadows. The first warmup frame and an extra final frame produced
the captures. 264,141 pixels changed by eight or more luma-weighted RGB units.

| Interval in milliseconds | Median | p95 |
| --- | ---: | ---: |
| Physics with contact and position reads | 0.500 | 1.745 |
| Pose assembly and tracking | 0.100 | 0.365 |
| Simulation combined | 0.630 | 1.950 |
| Encode and submit | 0.560 | 1.390 |
| Compute skinning | 27.363 | 39.429 |
| Shadow map | 65.196 | 99.505 |
| Color | 631.323 | 757.556 |
| Synchronized frame | 806.050 | 989.635 |

The initial upload was 4,422,472 bytes. Each measured frame used three
buffer writes totaling 98,576 bytes, zero new GPU buffers or textures and
zero Blood heap allocations. Rust recorded 642 requests across the run
(median 10, p95 16). Combined WASM memory grew by 65,536 bytes once.
Simulation fell below the 4 ms p95 target on this run. The software frame
time exceeded 16.67 ms by a wide margin, with the color pass the largest
cost. Physical GPU performance, native bridge cost and 60 FPS remain open.

## Public solver packets

Use `--mode vectors` to run the [solver packet API](../../../packages/physics/spatial.blood)
from [physics PR 256](https://github.com/kcc989/bloodsport/pull/256).
An application with typed handles can call `World.positions_into` on a
slice of bodies and discard output on failure. Crossing owns a fixed
array of 50 solver tokens. It uses the same public `Solver.vectors`
binding directly. Each pair returns two XY packets and one paired Z
packet. These are body origins, independent of collider shape or offset.
The 75 packets, 50 floor checks and one step cost 126 boundary crossings.
## Solver-owned gather

Use `--mode bulk` for the [public gather ABI](../../../packages/physics/GATHER.md)
introduced in [physics PR 261](https://github.com/kcc989/bloodsport/pull/261).
The [host](solver.mjs) checks ABI 1.0, starts a list with
`bsp_gather_begin(world,50,3)` and binds the 50 body IDs in input order.
Each tick, `bsp_gather_read` returns a borrowed pointer to 50 float32
XYZ triples. The host copies 600 bytes from solver memory into the
application's separate WASM memory before the next solver call.
A zero pointer aborts the frame and reports the solver status. Closing
the world releases the list. Rebind after restore. The test covers
reversed ordering, a bad last ID, lengths 0, 49 and 51, stale tokens
and unchanged published bytes on failure. The benchmark no longer
adds a private position extension to the solver.

### Current measurements

[Five Node runs](vectors-linux.json) using [fa29a0b](https://github.com/kcc989/bloodsport/commit/fa29a0b1c45c2cde2a181bf43457254ba917b7fb)
matched all four paths over 1,200 ticks each. The final save SHA-256
was `f3aa7b75f5729841ba3a8d914acfd60f20a2b091c4a6fe2afe44758c8afa3778`.
The read interval includes contact tests. Each entry below is the median
of five per-process p95 values in microseconds.

| CPU stage | Scalar | Spatial | Solver gather | Public vectors |
| --- | ---: | ---: | ---: | ---: |
| Step | 331.564 | 362.857 | 331.318 | 312.711 |
| Read | 43.313 | 41.891 | 15.463 | 30.225 |
| Pose | 68.338 | 89.084 | 92.693 | 79.416 |
| Simulation | 443.243 | 500.384 | 414.569 | 417.551 |

The solver gather had the lowest read p95 in all five processes. Its
simulation p95 range (295–485 µs) overlapped scalar (305–539 µs).
The data support fewer crossings and a cheaper read in this workload.
They do not establish a whole-frame gain.

The [1440p Chromium check](vectors-web.json) used 15 measured frames per
mode. All four runs matched at both RGBA endpoints and in the final
solver bytes. The scene changed by 244,629 pixels. Simulation p95 was
27.185, 15.430, 8.005 and 3.310 ms in table order. Compilation and other
software GPU tests overlapped these short runs. They establish state
and rendering parity only. The scalar default stays in place.

A [separate 60-frame gather run](gather-reference.json) used the same
1440p reference profile with no other application builds running. On
SwiftShader, simulation p95 was **2.335 ms**, including 1.975 ms step,
0.090 ms read and 0.445 ms pose p95. The synchronized frame reached
**1,196.785 ms** at p95. GPU pass timestamps gave 47.466 ms skinning,
111.444 ms shadow and 936.165 ms color p95. These separate percentiles
do not add. The frame time missed the 16.67 ms goal. The timed frames
used 52 solver crossings and three WebGPU writes (98,576 bytes) each.
They recorded zero Blood allocations, zero new GPU buffers or textures,
zero WASM page growth and 642 Rust allocation requests in total.
Reproduce with `python3 "$demo/run.py" "$work/project" "$work/standalone" --mode bulk --quality reference --frames 60`.

The [CPU comparison](paired.mjs) rotates which of the four worlds steps
first, verifies all 1,200 runner and palette updates byte for byte, and
checks identical initial and final solver saves. It excludes 120 warmup
ticks and times the complete read, including both per-tick views and
the copy. The [repeat runner](repeat.py) launches five fresh Node
processes and rejects any change in inputs, runtime version or final
state. It reports the median and range of per-process p95 values.
Use `node scripts/conformance/crowd/paired.mjs PROJECT NEW.json` for
one diagnostic run.

### Measured batch results

This older comparison used a [benchmark-local Rust adapter](https://github.com/kcc989/bloodsport/blob/ba771891dfcd1508d092050a771c2878ad983606/scripts/conformance/crowd/positions.rs).
It called `bsp_component` 150 times inside WASM, then copied the same
600-byte block. See the [current measurements](#current-measurements)
for the solver-owned gather.

The [five-run CPU report](bulk-linux.json) and [browser comparison](bulk-web.json)
use the same [ba77189](https://github.com/kcc989/bloodsport/commit/ba771891dfcd1508d092050a771c2878ad983606)
artifacts. On Linux with Node 24.22.3 the bulk read had the lowest p95
in each of the five trials. The full simulation ranges overlapped. All
three modes recorded zero Blood heap allocations and 10 Rust requests
at p95. Each run ended with the same 66,708-byte solver save, SHA-256
`f3aa7b75f5729841ba3a8d914acfd60f20a2b091c4a6fe2afe44758c8afa3778`.

| Median of five CPU p95 values, µs | Scalar | Spatial | Bulk |
| --- | ---: | ---: | ---: |
| Solver crossings per tick (count) | 201 | 152 | 52 |
| Step | 267.679 | 262.090 | 241.666 |
| Contacts and positions | 32.300 | 38.257 | 19.526 |
| Pose and placement | 70.239 | 58.791 | 71.325 |
| Combined | 378.083 | 367.392 | 326.112 |

Chromium 156 with SwiftShader ran each mode sequentially for 30 timed
frames at reference quality. The endpoint captures matched exactly
across modes, with 232,517 pixels changing between start and finish.
All three 65,212-byte saves matched. Each frame still uploaded 98,576
bytes to WebGPU. The extra 600-byte copy stays on the CPU.

| Browser p95, ms | Scalar | Spatial | Bulk |
| --- | ---: | ---: | ---: |
| Contacts and positions | 0.180 | 0.075 | 0.165 |
| Simulation | 5.110 | 1.285 | 3.560 |
| Skinning | 35.652 | 32.277 | 41.002 |
| Shadows | 91.997 | 68.984 | 161.442 |
| Color | 747.073 | 676.746 | 956.893 |
| Synchronized frame | 1045.820 | 828.035 | 1253.905 |

The sequential browser results varied even for unchanged GPU passes.
Keep scalar as the default pending target-device profiling. See the four-way test above for the subsequent solver-owned gather.

## Paired position reads

[Node 24 on Linux](paired-linux.json) alternated which of two independent
WASM worlds ran first on every tick. Both used the same artifacts from
[5a1692e](https://github.com/kcc989/bloodsport/commit/5a1692ee0a36adc2aa437615e8831556f5ab38e6).
The initial save, every travel array, runner record and 98,400-byte palette,
and the final 66,708-byte Rapier save matched byte for byte over 1,200
steps. The final save SHA-256 was
`f3aa7b75f5729841ba3a8d914acfd60f20a2b091c4a6fe2afe44758c8afa3778`.
Checks ran outside the timed regions. Timing excluded 120 warmup ticks.

| CPU stage, µs | Scalar median | Scalar p95 | Spatial median | Spatial p95 |
| --- | ---: | ---: | ---: | ---: |
| Step | 158.853 | 394.232 | 156.785 | 395.422 |
| Contacts and positions | 21.165 | 61.029 | 19.018 | 75.767 |
| Palette assembly and roots | 33.408 | 136.183 | 33.145 | 156.941 |
| Combined | 223.527 | 531.113 | 221.733 | 560.891 |

Both modes had zero Blood allocations and 10 Rust requests at p95. The
snapshot eliminated 49 calls but also gathered collider bounds and
returned packed 64-bit fields. Read p95 increased in this run. Scalar
remains the default. This shared host also ran service checks. Repeat
on target hardware before choosing a path.

[Chromium on SwiftShader](paired-web.json) ran 12 warmup and 30 measured
frames per mode at reference quality, plus an endpoint capture. Both
modes produced identical initial and final RGBA images and the same
65,212-byte save. Between endpoints 232,517 pixels changed. Scalar and
spatial simulation p95 were 4.140 and 2.745 ms. Synchronized p95 was
1,487.46 and 5,201.62 ms respectively. These sequential runs overlapped
other integration work at low scheduling priority. Use this result to
check correctness only. The software timings cannot distinguish a renderer
regression from contention or predict hardware throughput.
