# Crossing

Crossing defaults to **50 animated characters and 50 dynamic bodies in the same
frame**. The [200-body comparison](#compare-200-bodies) keeps physics
fixed while varying visible work and animation detail. The application owns
a 60 Hz clock, runner storage, gravity, lane speeds and a tracking camera.
The host kit supplies `physics`, `bbox3d`, `assets`, `animation`, `gfx`, the
shared Bloodshot core and the lit WebGPU adapter. The build checks this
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
across the two read strategies.
Use **Browser simulation** for the 4 ms target and **Synchronized** to
inspect total measured latency. This includes waiting for timestamp
readback and cannot establish display FPS. **GPU passes** takes the p95
after adding skin, shadow and color times within each frame. CPU submission
can overlap GPU execution. Do not add these columns. Inspect
`measurement/bulk/report.json` for per-frame allocations and WASM growth.

## Reproduce on Linux

Use Debian x86-64 with Blood 0.0.25, Node 22+, Chromium at
`/usr/bin/chromium`, Python 3.12, NumPy 2.3.5, Pillow 13.0.0 and Playwright
1.62.0. Use the [Blood and LLVM prerequisites](../../../README.md).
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
`state.bin`, `start.png` and `end.png` per mode. Compare runs scalar and bulk.
It requires identical saves, GPU inputs and decoded pixels at each
endpoint before writing `comparison.json`. Apple GPUs get a small
[pixel allowance](#pixel-differences-on-apple-gpus). Use `--mode scalar` (default)
or `--mode bulk` for a single run. Frame counts from 3 to 1,100 are supported with a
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
They use **one physics world per run**, with a single floor, 200 dynamic
balls and 200 contact checks per tick. One call reads
all positions of a tick. All runners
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
are from 28 December 2026 on a shared x86-64 cloud host with Blood 0.0.25,
Chromium 159 and SwiftShader software WebGPU. The 2560 × 1440 profile
used 1024² shadows. Each column is one run of 60 measured frames after warmup.

| Stage, p95 ms | All 200 | Compact to 50 | Compact, far rows at 15 Hz |
| --- | ---: | ---: | ---: |
| Physics step | 0.705 | 0.665 | 0.720 |
| Contacts and body reads | 0.490 | 0.440 | 0.405 |
| Select runners | 0.005 | 0.010 | 0.015 |
| Assemble palettes | 0.160 | 0.065 | 0.080 |
| Simulation including pose work | 1.255 | 1.205 | 1.210 |
| CPU encode and submit | 0.525 | 0.430 | 0.400 |
| WebGPU compute skinning | 79.674 | 23.932 | 23.944 |
| WebGPU shadows | 136.287 | 61.193 | 62.097 |
| WebGPU color | 466.930 | 378.698 | 405.263 |
| Synchronized wall time | 689.380 | 486.860 | 498.735 |

All final saves matched exactly. There were no Blood heap allocations, new
GPU buffers or textures, or WASM memory growth in the measured frames.

Compaction saved 295,200 upload bytes per frame. Both endpoint captures
matched the baseline exactly. Each of 4,800 retained palettes matched the
original source index over 96 ticks. The largest vertex radius sampled
across 48 phases was 0.498 rendered units or less, inside the 0.945 bound.

For the lower-rate policy, 1,440 far-row poses changed. Over 178,368
vertex comparisons the RMS difference was 0.001468 rendered units and
the peak was 0.013657. The two endpoint images differed from the baseline
at 27,014 and 26,995 pixels. These errors describe this clip and scale.
They do not measure planted-foot drift or attachment accuracy.

The lower-rate interpolation did not improve the frame time. One run cannot
establish a stable speedup. All runs missed 16.67 ms on the software backend.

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
queries, Git, Node 22+, Xcode command line tools and Python 3.12. Set up the Python environment once, then run from the root.

```sh
python3 -m venv .tools/crowd-venv
source .tools/crowd-venv/bin/activate
python3 -m pip install numpy==2.3.5 Pillow==13.0.0 playwright==1.62.0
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

* One physics step advances 50 frictionless balls against one static
  floor. Every tick checks all 50 contacts and all forward distances. The
  application applies each body's displacement relative to nominal camera
  travel to all 41 joint translations. The separate Node test checks 1,200
  steps, 2,460,000 joint translations, invalid lengths and stale handles.
  There are no body-to-body collisions or ragdolls in this fixture.
* Browser wall time covers the step, the reads, pose assembly and command
  encoding in separate intervals. Simulation spans the first three. The scalar
  path reads each body with `World.state`. The bulk path reads all positions
  with one call. Setup and counter reads are separate.
* A timestamp query pair brackets each WebGPU pass. The runner resolves
  and maps six timestamps per frame before proceeding. Synchronized time
  includes submission, scheduling and readback. It cannot measure presented
  FPS. Percentiles use nearest rank. Column percentiles need not add up.
* Blood's heap counter is checked against allocations during loading. WASM
  page growth is measured separately. WebGPU counts cover explicit buffer and
  texture creation. JS objects, driver allocations and memory residency remain
  unmeasured.

Run `python3 scripts/conformance/crowd/test_report.py` to recompute the
recorded percentiles and check rejection of missing data and a software
adapter in the Apple profile. This offline check requires the Python
dependencies above and no GPU.

## Measurements for 50 bodies

[Raw measurements](swiftshader.json) and the [comparison of both reads](reads.json)
use the same host and build as above. The runner discarded 12 warmup frames
and recorded 60 frames per mode at 2560 × 1440 with 1024² shadows.

| Interval, p95 ms | Scalar | Bulk |
| --- | ---: | ---: |
| Physics step | 0.410 | 2.145 |
| Contacts and positions | 0.170 | 0.175 |
| Pose assembly and tracking | 0.105 | 0.110 |
| Simulation combined | 0.655 | 2.295 |
| Encode and submit | 0.360 | 0.970 |
| Compute skinning | 22.038 | 25.137 |
| Shadow map | 64.989 | 64.917 |
| Color | 381.998 | 399.169 |
| Synchronized frame | 501.435 | 515.430 |

Both modes gave identical GPU inputs, pixels and 83,446-byte saves. The step is
the same code in both, so its spread is from the shared host. Medians were
0.265 and 0.275 ms. Each measured frame wrote 98,576 bytes to the GPU, with no
new buffers, textures, Blood allocations or WASM growth.

The [CPU comparison](paired.mjs) steps two worlds in turn, verifies all 1,200
runner and palette updates byte for byte, and checks that the first and last
saves are the same. It excludes 120 warmup ticks. The [repeat runner](repeat.py)
launches five fresh Node processes. [Its result](cpu.json) with Node 22:

| Median of five p95 values, µs | Scalar | Bulk |
| --- | ---: | ---: |
| Step | 106.9 | 105.5 |
| Contacts and positions | 107.1 | 81.6 |
| Pose and placement | 30.5 | 29.8 |
| Combined | 221.2 | 194.7 |

These numbers say nothing about a physical GPU, native code or display timing.
