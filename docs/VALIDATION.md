# Integration validation

The normal Linux pull request job runs `scripts/bootstrap.sh` and
`scripts/check.sh`. The manual suite runs those default checks after
bootstrap, then adds native libraries and a headless browser. It does not
publish a site or require a display.
The full script defaults to a 900-second GNU timeout. Override it with `BLOODSPORT_FULL_TIMEOUT` for slower machines.
The default job verifies the reuse index, compares pinned audio extractions and
typechecks the alternate browser manifests in isolation
so renamed physics services are caught without a Rust build.

## Recorded runs

The manual checks below ran on Debian 13 x86-64 with the versions listed
in the reproduction instructions. Each row names the tested source tree.
Elapsed times include compilation and local device emulation. Dependencies
and compiler caches can be warm. Browser graphics used SwiftShader.

| Revision | Command | Observed result |
| --- | --- | --- |
| [07dfc1f](https://github.com/kcc989/bloodsport/commit/07dfc1fa4afd5c901e1371af9352845c78fa3cfb) | [Optional packages](SDK.md#select-helpers-independently) and Crossing smoke check | Isolated clock, action, replay and world installations executed 3, 7, 2 and 5 tests. The browser build matched all eight Crossing artifact digests from 3daeaed and passed three timed frames. Node checked 1,200 steps and 2,460,000 joint translations. |
| [eae68e8](https://github.com/kcc989/bloodsport/commit/eae68e8908bddbaa058763ea9b5ef6b14651c91e) | `scripts/check-sdk.sh` and [sensing client](../scripts/conformance/sensing.sh) | Portable and host archive pairs were byte-identical within each format. All 11 clock and action tests and the WASM boundary checks passed. Two sensing tests passed. All 507 native scans matched the analytic oracle and Chromium reproduced the traces within 1e-5. |
| [3daeaed](https://github.com/kcc989/bloodsport/commit/3daeaedd562148a27f59c1edeb6e3d75b53f5d01) | [Crossing](../scripts/conformance/crowd) | 50 animated instances with 50 dynamic bodies at 1440p. Across 60 measured frames the p95 simulation was 1.950 ms. The synchronized frame took 989.635 ms at p95 on SwiftShader. |
| [12be504](https://github.com/kcc989/bloodsport/commit/12be50412915c6e915b7cbe082a896a5f4372004) | [Default CI including reuse and audio checks](https://github.com/kcc989/bloodsport/actions/runs/52231852231) | Passed in 72 s. |
| [305b63d](https://github.com/kcc989/bloodsport/commit/305b63dc5749d5f570b65fc58101c2f39845a538) | [Audio and Pilot clients](../scripts/conformance/SERVICES.md) | Both used host archive `1fa9c1bbfe303d979da3ead2994ccfb7f2a8a3b26a56d740bf7d755c25313f4e`. All 15 audio tests, native PCM and Web Audio passed. Native and browser trajectories matched with 45 contact steps for direct travel and zero for steering. |
| [967da34](https://github.com/kcc989/bloodsport/commit/967da34dff080c2ad14e7ed4e78b81fd13445775) | `scripts/full.sh` | Passed in 572 s. Default Blood checks passed 167 tests (24 executed, 143 cached). The final workspace pass executed all 223 tests with no skips or refusals. All 12 Rust tests passed. |
| [967da34](https://github.com/kcc989/bloodsport/commit/967da34dff080c2ad14e7ed4e78b81fd13445775) | [Repeated teardown](../scripts/conformance/LIFETIME.md) | Passed 200 native device cycles with 800 readbacks and 83 browser generations. Four sampled browser frames matched the initial native RGBA exactly. |
| [424493d](https://github.com/kcc989/bloodsport/commit/424493d55e7796bf01118bdd132d7398e50d330a) | [Browser lifetime](../scripts/conformance/LIFETIME.md) | Passed 1,800.406 s with 1,603 releases, zero tracked objects after each release and 55 identical canvas samples. This row covers Signal Field alone. |
| [3268b1c](https://github.com/kcc989/bloodsport/commit/3268b1c664262cf5291fd9cfa3260d5117937c47) | [Four independent service clients](../scripts/conformance/SERVICES.md) | Passed in 103.3 s. One local host archive supplied cooked animation, audio, input with graphics and navigation with physics. Each installation checked package, host and grant sets. |
| [140fa44](https://github.com/kcc989/bloodsport/commit/140fa44ee2eba5aaac41e504f0ebf6f0ce0a4bf5) | [Three-client matrix](../scripts/conformance/README.md#run-the-selection-matrix) | Passed in 80.9 s. All 540 Linux and WASM packets were byte-identical. All five SwiftShader captures matched exactly. Both indexed captures also matched after device recreation. |
| [3bf044e](https://github.com/kcc989/bloodsport/commit/3bf044eaaf17fc273395a0a871fa8d9b50c62a17) | [Foundation CI](https://github.com/kcc989/bloodsport/actions/runs/52227636927) | Passed in 51 s. |
| [aea57a4](https://github.com/kcc989/bloodsport/commit/aea57a42fddccc2677bd7efb1cc04afb1cb376c4) | `scripts/full.sh` | Passed in 509 s. Default Blood checks passed 128 tests (67 executed, 61 cached). Final workspace pass reported 171 passes (61 executed, 110 cached), no skips or refusals. All 11 Rust tests passed. |
| [70575fc](https://github.com/kcc989/bloodsport/commit/70575fcac07a577996f6c041e94664b6e34c2ae8) | `scripts/full.sh` | Passed in 481 s. All 92 default Blood tests executed. The final workspace pass reported 124 passes (47 executed, 77 cached), zero skips or refusals. Eight Rust tests passed. |
| [770269f](https://github.com/kcc989/bloodsport/commit/770269f5f52cdaa9706a986d18b856348495da4b) | [Default CI job](https://github.com/kcc989/bloodsport/actions/runs/52223321151) | Passed in 59 s. |
| [6c149b6](https://github.com/kcc989/bloodsport/commit/6c149b6c5b01c59ec37b8ae3f902ecb94f7bedf6) | `scripts/full.sh` | Passed in 265 s on a clean Git tree with warm caches. The final Blood pass reported 94 passes (31 executed and 63 cached), no skips or refusals. The Relay gate and delivery, standalone templates, native and browser rig comparisons, and 240-step checkpoint continuation in separate processes passed. |
| [19c19c9](https://github.com/kcc989/bloodsport/commit/19c19c96fea766568df6b0e086edcc5885771973) | `scripts/full.sh` | Passed in 400 s. Final Blood pass reported 83 passes, including 55 cached results. Six rig scenes matched native readback within one RGB level. Browser physics passed 10,000 paired replay steps and 240 restored steps. |
| [8cb45dd](https://github.com/kcc989/bloodsport/commit/8cb45dd3ea61a9dd57b108c5cb1d176ea1a8a40c) | [Pull request job](https://github.com/kcc989/bloodsport/actions/runs/52220104627) | Default checks passed in 73 s. Heavy host checks remain manual. |

The 967da34 run used a clean detached Git worktree with warm caches and
existing build directories. The two portable archive builds reproduced
SHA-256 `f343b23b8923e7c6aaff671a04973615563956eed45a0367e5e9291ed95006a7`.
The run checked the isolated platform install and templates, navigation,
SDL and Web Audio, six rig scenes within one RGB level, 10,000 paired
physics steps on each target, 240 restored steps and 1,408 mutation
verdicts. Relay passed route, jump, pause, audio, arrival, reset and cleanup.
Rust warned about deprecated `AtomicU32::fetch_update`. The service clients
and lifetime runs are separate manual checks. Timing varies under load.
A local default check during concurrent graphics and integration runs took
143 s at 8ab4898, including a transient HTTP 503 retry. The subsequent
12be504 revision checks the same audio inputs locally.

The [selection report](../scripts/conformance/evidence/matrix.json) uses
the runner introduced with this report. The SDK, application fixtures and
graphics hosts were from 140fa44. All three projects used one archive
with SHA-256 `d61b015839f2629ab8aee6175ce5947693a86ae45ccd20ef71df2342fd0ce158`.
The individual [Sweep](../scripts/conformance/evidence/sweep.json),
[Mobile](../scripts/conformance/evidence/mobile.json) and
[Glider](../scripts/conformance/evidence/glider.json) reports include
artifact hashes. Cargo and Blood used warm caches.

The aea57a4 run used a clean detached worktree with warm caches and
previous build directories. Both portable source archives reproduced
digest `9f72d27700da9072d63550fd64e2f1b4351f74e20a5ed00460ae3e7b2d2d91b8`.
The run checked navigation and replanning, six native/browser rig
comparisons within one RGB level, SDL disk output and Web Audio. Native
and WASM physics each passed 10,000 paired replay steps and 240 restored
steps. The browser agreed on 1,408 scene mutation verdicts. Relay passed
route, jump, pause, sound, arrival, reset and cleanup. Rust reported a
deprecated `AtomicU32::fetch_update` call. This run predates bs_scene
and the indexed conformance profile.

The 70575fc run used a clean worktree, fresh native and WASM build outputs
and the verified Linux wgpu-native zip. Bootstrap and a hello smoke run
preceded timing. Cargo and npm could reuse downloaded sources. Both source
kit builds produced SHA-256
`9de738c49d59557ee3a6d83efb0b15d5ad6dc391458a7dac6bb41dc2ba0c2584`.
The isolated platform client, all four CLI templates, six native/browser rig
comparisons within one RGB level, input transfer and Relay delivery
passed. Both physics targets passed 10,000 paired replay steps and 240
restored steps. Rust warned about deprecated `AtomicU32::fetch_update`.

Separate checks after that run included static scene inspection at
[cfd755b](https://github.com/kcc989/bloodsport/commit/cfd755b39ba492f596c1c3d2259fc438c816a150)
with `examples/assets/run.sh`. A raw download returned HTTP 503, so the two
GLBs came from the GitHub contents API at the same pinned revision. Both
digests matched, 22 Blood tests passed and eight invalid scenes were
rejected. The [reuse index](reuse.json) covered 42 directories at
[b719bb2](https://github.com/kcc989/bloodsport/commit/b719bb22bf8c065d8aa7abfd7581dd53513008cc).
That revision also passed the `input.decode` lookup in the [SDK guide](SDK.md).

The minimal starter imports the clock helper. The observable starter uses
replay and inspection. Both run outside the repository without the optional
world package. The independent package check excludes examples, extras
and tools from its temporary SDK workspace.

## Reproduce the manual suite

Start with the [default prerequisites](../README.md) and Linux x86-64.
The verification environment used Debian 13, Blood 0.0.25, Clang and LLD
19.1.7, SDL2 2.32.4 development files, Rust and Cargo 1.101.0, Node 24.22.3 with npm 11.19.1,
Playwright 1.62.0, Pillow 13.0.0 and Chromium 156.0.8078.79 at
`/usr/bin/chromium`. Install the Rust `wasm32-unknown-unknown` target.
The optional `scripts/wgpu.sh` installer verifies the
[wgpu-native 29.0.1.1 checksum](../examples/draw/README.md#native-offscreen-check).
Pass an existing release zip as its only argument for offline installation. The native Vulkan
loader needs an ICD. The tested software path used Chromium's SwiftShader.

For a Debian 13 development host, install the following system packages
with your package manager. Ensure Node 22+ with npm and rustup are on PATH
separately. The Rust commands below set the version for this shell. The
Python environment lives outside the checkout.

```sh
sudo apt-get install build-essential git curl ca-certificates patch libdigest-sha-perl \
  clang-19 lld-19 python3-venv libsdl2-dev libvulkan1 chromium unzip
export PATH="/usr/lib/llvm-19/bin:$PATH"
rustup toolchain install 1.101.0 --profile minimal --target wasm32-unknown-unknown
export RUSTUP_TOOLCHAIN=1.101.0
python3 -m venv "$HOME/.venvs/bloodsport"
. "$HOME/.venvs/bloodsport/bin/activate"
python3 -m pip install playwright==1.62.0 Pillow==13.0.0
scripts/bootstrap.sh
scripts/wgpu.sh
export WGPU_HOME="$PWD/.tools/wgpu-v29.0.1.1"
export VK_ICD_FILENAMES=/usr/lib/chromium/vk_swiftshader_icd.json
scripts/full.sh
```

Use an installed Vulkan ICD if the Chromium package omits SwiftShader.
`scripts/full.sh` does not require a native window. A real desktop or virtual
display is needed for the separate SDL window tests. The bootstrap script
also recognizes Linux arm64 and macOS arm64 compiler archives. The native
integration commands and installer here target Linux x86-64 only. The first run downloads
the pinned Detour checkout and Cargo dependencies. Run from a clean tree
with the Blood cache outside the repository. For individual commands below,
use `export PATH="$PWD/.tools/blood:$PATH"` and the same host environment.
Each browser test uses a disposable local fixture.

## What the checks cover

| Area | Reproduce from the root | Scope and limits |
| --- | --- | --- |
| Composition | `scripts/check.sh`, then `python3 scripts/check-independent.py` | Native courier loop in an eight-member workspace. All public packages typecheck together without extras, tools, examples or a global world. The separate `scripts/check-sdk.sh` extracts a local source archive and runs a one-package client. |
| External source kits | [Run the standalone matrix](../scripts/conformance/README.md#run-the-selection-matrix) | Three independent Linux and WASM applications with different dependency sets. Indexed recovery after explicit device destruction. Separate from `scripts/full.sh`. |
| Navigation and animation | `blood run nav_demo.main` and `blood run demo.main` after default checks | Detour obstacle routing, disc avoidance, replanning, Bloodshot poses, deformation and caller-owned draw records. |
| Browser navigation | `examples/nav-web/run.sh` | Locked npm dependencies, local Recast bake and Detour WASM corner queries under Chromium. |
| Combined scene | `examples/interactive-platform/build.sh`, `node examples/interactive-platform/test.mjs`, then `python3 examples/interactive-platform/check_web.py` | Rapier with keyboard, pause, resize, touch and WebGPU canvas checks. No physical controller or display. |
| Relay | `examples/relay/build.sh` and `python3 examples/relay/check_web.py` | U-shaped Detour route, physical jump, application gate, skinned rendering, optional Web Audio source scheduling and reset. |
| Replay | `python3 tools/cli/test_cli.py` and `python3 tools/cli/test_adapter.py` | Native record, restore, inspection and mismatch handling. |
| Native graphics | `examples/draw/build.sh`, then `python3 tools/cli/test_capture.py` | wgpu-native offscreen readback and comparison on software Vulkan. No physical GPU timing or window presentation. |
| Browser graphics | `python3 examples/draw/check_web.py` after draw build | WebGPU canvas pixel checks and pointer movement in Chromium. |
| Skinned mesh | `examples/skin/build.sh` and `python3 examples/skin/check_web.py` | Native skinning and a 10,280-vertex indexed WebGPU fixture. Browser pixel checks use software Vulkan. |
| Rig batches | `examples/rig-view/build.sh`, `examples/rig-view/native.sh`, then `python3 examples/rig-view/check_web.py --compare` | Lit 1, 10 and 50 instance poses with shadows. Compares native readback with browser scene pixels. |
| Independent projects | `python3 tools/cli/test_projects.py` | CLI creates the minimal and observable templates outside the SDK checkout, then checks, tests and benchmarks it. The native example has no replay dependency. |
| Graphics and physics starters | `python3 tools/cli/test_portable.py` | Build native and web exports in temporary projects. Check exported native symbols and Chromium canvas response to input. |
| Input | `python3 scripts/check-platform.py` | Chromium key edges, focus, touch, resize, pointer lock and shutdown. Physical controller hardware untested. |
| Audio | `examples/audio-sdl/run.sh`, `BLOOD_SOURCE="$PWD/vendor/blood" examples/audio/run.sh`, then `python3 examples/audio/browser.py` | SDL dummy and disk drivers, native stereo PCM, offline Web Audio gain and stop, and a streamed buffer test that intentionally exercises underruns. No speakers or latency measurement. |
| Physics | `examples/physics/verify.sh --web`, then `python3 examples/physics/browser_test.py` | Native Rapier and Chromium WASM replay. Paired runs check repeatability within each target. No cross-platform bitwise guarantee. |

The manual suite also builds the indexed GLB example and runs
`python3 examples/mesh/check_web.py`. Its native path validates decoded
packets. The indexed renderer runs in WebGPU. macOS, Windows, Safari and
Firefox are outside this matrix.

## Open acceptance checks

Prioritize the following [specification targets](SPEC.md#12-acceptance-criteria-and-performance-targets)
when validating a release candidate.

1. Run [Crossing on Apple Silicon](../scripts/conformance/crowd#apple-silicon-hardware-run)
   and separately measure native presentation at 1440p with one and
   50 characters. The integrated software test meets the 4 ms simulation
   threshold on its recorded run. It misses the frame budget and leaves
   the Apple M4 Pro target unverified. The 201 scalar solver calls per tick
   are a candidate for batching if profiling shows bridge overhead.
2. Combine resize and loss recovery with a hardware soak and measure
   driver allocations. The [lifetime tests](../scripts/conformance/LIFETIME.md)
   track repeated creation and release at a fixed size. The indexed test
   deliberately destroys the browser device in a separate run. Native
   teardown is orderly. Physical driver failure remains untested.
3. Instrument input through presentation under load and count distinct
   captured frames. Event queue times and packet replay do not measure
   visible feedback latency or sustained capture rate.
4. Exercise the source kits on additional platforms and audit native
   dependencies before distribution. Original SDK licensing is undecided.

## Which evidence applies to a release

| Spec area | Evidence available | Remaining check |
| --- | --- | --- |
| Independent composition | [Service clients](../scripts/conformance/SERVICES.md), [optional helpers](SDK.md#select-helpers-independently) and [custom world](../examples/custom-world) | Repeat selected installations on other operating systems. |
| Physics and replay | Same-backend 10,000-step runs, checkpoint restoration and sensor queries | Confirm the intended shipping backend, version and settings. |
| Character motion | [Two-rig foot tests](../examples/animation/lock) and [Crossing](../scripts/conformance/crowd) | Report attachment and planted-foot RMS on representative clips. The crowd uses cached poses and spherical colliders. |
| Rendering and cleanup | Browser pass timestamps, [teardown](../scripts/conformance/LIFETIME.md) and device recreation | Measure physical driver memory and end-to-end presentation. |
| Input, capture and iteration | Input edges and recorded trajectories, sampled images and CI times | Measure input-to-display latency, distinct capture rate and warm tuning reload under the same load. |
