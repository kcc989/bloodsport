# Crossing

Crossing runs **50 animated characters and 50 dynamic bodies in the same
frame**. It is an optional external application. The app owns a fixed 60 Hz
clock, an array of 50 runners, gravity, lane speeds and a tracking camera.
The host kit supplies `physics`, `assets`, `animation`, `gfx`, the shared
Bloodshot core, Rapier and the lit WebGPU adapter. The build checks this
exact dependency set and audits the installation. There is no world,
scheduler or entity package in the project.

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
vectors. It requires identical saves and decoded pixels at each endpoint
before writing `comparison.json`. Use `--mode scalar` (default),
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

### Fixed quality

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

This local entry point is **unverified on macOS**. Use a clean native arm64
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
This path needs no experimental position adapter.

[Five Node runs](vectors-linux.json) using [9a39261](https://github.com/kcc989/bloodsport/commit/9a392618c0fbc11ab2f23a404b061c638ac0eea9)
matched all four paths over 1,200 ticks each. The final save SHA-256
was `f3aa7b75f5729841ba3a8d914acfd60f20a2b091c4a6fe2afe44758c8afa3778`.
The read interval includes contact tests. Each entry below is the median
of five per-process p95 values in microseconds.

| CPU stage | Scalar | Spatial | Bulk experiment | Public vectors |
| --- | ---: | ---: | ---: | ---: |
| Step | 255.397 | 244.914 | 261.432 | 245.133 |
| Read | 41.832 | 38.695 | 23.535 | 28.549 |
| Pose | 65.280 | 68.992 | 63.754 | 68.706 |
| Simulation | 340.851 | 338.231 | 350.215 | 316.010 |

The [1440p Chromium check](vectors-web.json) used 15 measured frames per
mode. All four runs matched at both RGBA endpoints and in the final
solver bytes. The scene changed by 244,629 pixels. Simulation p95 was
3.330, 5.775, 2.320 and 7.250 ms in table order. Compilation and other
software GPU tests overlapped these short runs. They establish state
and rendering parity only. The scalar default stays in place.

### Request for the physics maintainer

The paired API covers today's workload. For a future single-call test,
please expose an optional solver-owned gather for an ordered list of body
tokens. Preserve duplicates, reject stale worlds and handles, and provide
a versioned read-only view of XYZ triples with an explicit lifetime and
count. The host should copy between separate WASM memories. A checked
native output slice would allow the same test without JS. Compare against
the existing packet path before making any default change.

## Body position batch

The [experimental adapter](positions.rs) lives in the benchmark. The build
adds it only to the instrumented solver copy. It uses the public
`bsp_component` function 150 times inside WASM and sends the results to
the app with one bridge call and a 600-byte copy per tick. This isolates
boundary costs. A general solver-native gather could also reduce repeated
body lookups. The installed SDK and the scalar default remain unchanged.

Each app owns a separate solver instance. The [host](solver.mjs) requires
Crossing ABI 1.0, asks Blood for the world and 50 body IDs, and binds
those IDs in order before timing. Rebind all slots when changing worlds.
After each step, `crossing_positions(world,50)` returns a borrowed,
four-byte-aligned WASM32 offset to 50 little-endian float32 XYZ triples
in metres. The host immediately copies those bytes into a dedicated
region in Blood memory before calling any other solver function. The
two instances never exchange raw pointers. Zero indicates failure.
Missing or stale handles, an invalid count or a nonfinite coordinate
leave the previous result intact. The test covers reversed ordering,
a bad last ID, lengths 0, 49 and 51, and reads after close.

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
Keep scalar as the default pending target-device profiling. Test a
solver-owned gather before adopting any new public API.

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
