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
timeout 660s python3 "$demo/run.py" "$work/project" "$work/results" --frames 60
```

Use a new destination for each build or measurement. The SDK comes from
committed HEAD. The application sources and instrumentation come from the
working tree. The build hashes all web artifacts and stores the SDK revision
and archive digest in `build.json`. The runner verifies these inputs, starts
a loopback server, requires the requested backend and saves `report.json`,
`start.png` and `end.png`. Frame counts from 3 to 1,100 are supported with a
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

## Apple Silicon hardware run

This local entry point is **unverified on macOS**. Use a clean native arm64
shell on an Apple Silicon Mac, local Google Chrome with WebGPU timestamp
queries, Git, Xcode command line tools, Python 3.12, rustup and a current
stable Rust. Set up the Python environment once, then run from the root.

```sh
python3 -m venv .tools/crowd-venv
source .tools/crowd-venv/bin/activate
python3 -m pip install numpy==2.3.5 Pillow==13.0.0 playwright==1.62.0
rustup target add wasm32-unknown-unknown
scripts/conformance/crowd/apple.sh "$PWD/target/crowd-apple"
```

The script bootstraps the pinned Blood release, records the chip and
toolchain in `environment.txt`, and launches a visible Chrome window with
a fresh browser context. Keep it in the foreground. It collects 600 frames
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
  solver import passes through a counting wrapper. There are 201 calls per
  frame for one step, 50 contacts and 150 position components. Three calls
  from JS to Blood update physics, assemble the pose batch and place roots.
  Counter reads and the setup calls are outside these three calls.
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
