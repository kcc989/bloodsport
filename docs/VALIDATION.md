# Integration validation

For a short list of tested revisions, commands and limits, see the
[integration handoff](HANDOFF.md).

The normal Linux pull request job runs `scripts/bootstrap.sh` and
`scripts/check.sh`. The manual suite runs those default checks after
bootstrap, then adds native libraries and a headless browser. It does not
publish a site or require a display.
The full script defaults to a 900-second GNU timeout. Use `BLOODSPORT_FULL_TIMEOUT=1500s scripts/full.sh` for a slower or shared build host.
The default job verifies the reuse index, compares pinned audio extractions and
typechecks the alternate browser manifests in isolation
so renamed physics services are caught without a Rust build.

## Platform compatibility

Start with the [Linux setup](#reproduce-the-manual-suite). The paths below
cover different parts of the SDK. A compiler download, a WASM build and a
working window each need separate verification.

| Host | Exercised path | How to repeat | Limit |
| --- | --- | --- | --- |
| Debian 13 x86-64, native | Blood shared libraries, Rapier and offscreen bgpu Vulkan | [Glider](../examples/glider), [four installed clients](../scripts/conformance/README.md#run-the-selection-matrix) | SwiftShader CPU adapter. No presentation timing. |
| Chromium 156 on that host | WASM application and solver, WebGPU playback, input and readback | Same four clients, [Relay](../scripts/conformance/relay) for Web Audio and navigation | Headless SwiftShader. Other browsers and actual audio hardware need separate runs. |
| Linux x86-64 without a display | Native headless programs, SDL disk output, Node WASM and replay | `scripts/full.sh` with Chromium and software Vulkan installed | A display server is unnecessary. SDL window tests are separate. |
| Linux arm64 | Bootstrap recognizes a compiler archive | `scripts/bootstrap.sh` | Neither the archived compiler nor the native suite was verified here. |
| macOS arm64 | Bootstrap recognizes a compiler archive. [Apple browser benchmark](../scripts/conformance/crowd#apple-silicon-hardware-run) is available. | Use the linked hardware procedure on a compatible Mac | Native Metal presentation, audio, input and M4 Pro timing remain open. Linux link settings and shared libraries are platform-specific. |

The [source ledger](REUSE.md) identifies the pinned Bloodshot source,
notices and modifications. Run `scripts/vendor.sh` and
`python3 scripts/check-reuse.py` from the root. With Cargo installed,
`python3 scripts/licenses.py | cmp - docs/DEPENDENCIES.md` also checks
the locked package metadata against the documented declarations.

## Check an installation

Start with the [SDK package matrix](SDK.md#select-packages) and the
[Linux setup](#reproduce-the-manual-suite). Each command below makes its
own external installation from committed sources. Only the first runs
in `scripts/full.sh`. The rest are independent manual checks.

| Command from the checkout | Native Linux | Chromium | Extra requirements and limits |
| --- | --- | --- | --- |
| `scripts/check-sdk.sh` | Platform-only consumer, clock and action windows | Node runs the WASM test | Python, Blood and Node. Checks archive inventory, dependencies and rejection cases. |
| `examples/glider/run.sh ../my-glider` | Input, Rapier, triangle readback | Same scene and replay | [Glider prerequisites](../examples/glider). Keeps the project. |
| `scripts/conformance/sdl.sh` | SDL disk queue, dummy lifecycle, headless input replay | No browser run | SDL2 development files. No physical output, focus or pointer lock. |
| [Installed hosts](SDK.md#use-installed-sdl-sources) | Pulse in Xvfb, Lockgate reference | Replay and navigation workers | SDL2 and Xvfb. No hardware timing. |
| `scripts/conformance/studio/install.sh ../my-studio` | Offscreen HDR, outline, stereo PCM | Editable jumps and Web Audio | [Afterglow](../scripts/conformance/studio) uses the same Knight and six SDK capabilities. |
| `scripts/conformance/steps/install.sh ../my-footwork` | CPU and GPU skinning | Same tape with editable jump | [Footwork](../scripts/conformance/steps) uses the CC0 Knight, NumPy and lit renderer. |
| `scripts/conformance/causeway/install.sh ../my-causeway --web` | Route swaps, body staging and verified asset reload | Concurrent geometry requests and HTTP ranges | [Causeway](../scripts/conformance/causeway#compare-with-chromium) needs JSPI. Omit `--web` for a native-only install. |
| [Radial constraints](../scripts/conformance/README.md#physics-without-a-renderer) | Solver-only spring, rope and portable scene | Same cases in WASM | Cargo, WASM target, Chromium and Playwright. No renderer. |
| [Field gallery](../scripts/conformance/README.md#compute-and-rendering-commands) | Commands and public shaders | Paired motion vectors, resizes and history resets | NumPy, Pillow, Playwright, Chromium and bgpu. Morph poses only in Flight. |
| [Skinned motion](../scripts/conformance/skinned-motion.sh) | Paired CPU and compute skinning, motion vectors and a NumPy projection | Canvas comparison and device recreation | Same graphics tools, CC0 Knight. No physics or world package. |
| [Materials](QUICKSTART.md#imported-materials) | Render imported glTF ranges | Compare packed maps and shaded captures | Same graphics tools. Separate assets and lit graphics install. |
| `scripts/conformance/pose.sh` | Analytic retarget test and articulated bodies | Physical handoff and controller traces | Cargo with WASM target, Playwright. Builds Rapier from locked source. No renderer. |
| `examples/animation/inspector.sh --mapping` | Rig mapping and twist reference | Mapping, masks, twist, arm deformation | NumPy and [four pinned assets](../examples/animation/README.md#cross-rig-masks-and-rest-frame-transfer). Unmapped joints remain an application decision. |
| `examples/rig-view/morph.sh --spot` or `--many` | Lit readback | Lit readback and device rebuild | NumPy, bgpu, [CC0 Knight](../examples/rig-view/CHARACTER.md). Separate [shadow](../examples/rig-view/SPOT.md) and [light selection](../examples/rig-view/MANY.md) comparisons. |

## Recorded runs

The manual checks below ran on Debian 13 x86-64 with the versions listed
in the reproduction instructions. Each row names the tested source tree.
Elapsed times include compilation and local device emulation. Dependencies
and compiler caches can be warm. Browser graphics used SwiftShader.

| Revision | Command | Observed result |
| --- | --- | --- |
| [646427d](https://github.com/kcc989/bloodsport/commit/646427d70d5c53ce9cbfa0c6ced8f7d06569061c) | `BLOODSPORT_FULL_TIMEOUT=1500s scripts/full.sh` | Uninterrupted in 888.290 s. All 333 core and 429 final workspace tests passed with zero skipped or refused. Physics passed 15 Rust and 94 isolated Blood tests, 10,000 paired replay steps, 240 restored browser steps and 271 controller frames. Relay verified routing, jump, pause, audio, arrival, reset and cleanup. |
| [646427d](https://github.com/kcc989/bloodsport/commit/646427d70d5c53ce9cbfa0c6ced8f7d06569061c) | [First run and Causeway](HANDOFF.md#first-run) | Blood 0.0.25 checksum and hello passed. Standalone audio and navigation passed 20 and 24 tests respectively. The external kit passed 165 tests and its final audit. 400 trips per host matched across four scenarios. Native RSS rose 80 KiB and collected JS heap rose 139,064 bytes. |
| [646427d](https://github.com/kcc989/bloodsport/commit/646427d70d5c53ce9cbfa0c6ced8f7d06569061c) | [Crossing](HANDOFF.md#benchmark-and-open-targets) at 1440p, 11 report tests | On shared CPU with SwiftShader at reduced process priority, all four strategies matched captures and solver saves. Bulk p95 was 2.445 ms simulation, 1,498.213 ms for passes and 1,622.440 ms synchronized. Scalar and vectors missed 4 ms simulation p95. All four missed 60 Hz. Only 12 frames per mode. No physical GPU test. |
| [472b774](https://github.com/kcc989/bloodsport/commit/472b774bad4295a92d4f08cc620433231b1422e4) | `BLOODSPORT_FULL_TIMEOUT=1500s scripts/full.sh` | One uninterrupted pass in 734 s. All 333 core and 429 final tests passed, plus 15 Rust and 94 isolated physics tests, 10,000 paired replay steps, 240 restored browser steps, 271 controller frames and Relay cleanup. |
| [472b774](https://github.com/kcc989/bloodsport/commit/472b774bad4295a92d4f08cc620433231b1422e4) | [Merged Causeway](../scripts/conformance/causeway#overlap-delivery-with-simulation) in a separate worktree | Verified Blood 0.0.25 bootstrap, `hello.main`, 165 installed tests, 12 range comparisons and 400 overlapping trips on each host. All four modes shared the first 240 ticks. Failed requests retained a byte-identical 1,074-tick trace. The installed sources matched the kit after the run. |
| [472b774](https://github.com/kcc989/bloodsport/commit/472b774bad4295a92d4f08cc620433231b1422e4) | [Crossing](../scripts/conformance/crowd#one-command-comparison) preview and reference presets, 11 report tests | SwiftShader matched both captured frames and the final solver save across four read strategies within each preset. At 1440p, bulk p95 was 3.010 ms for simulation, 959.387 ms for passes and 1,040.600 ms synchronized. At 720p, the bulk simulation p95 was 9.590 ms. Only 12 measured frames per mode. Do not rank the strategies from these samples. |
| [ba851c9](https://github.com/kcc989/bloodsport/commit/ba851c9999ac4c2757769ee91d7e796dfb8242d4) | [Overlapping delivery](../scripts/conformance/causeway#paired-overlap-results), `browser.py --overlap 400` | Native and Chromium each completed 401,900 ticks. All four trace digests matched across hosts. Successful delivery changed speed at tick 240. Bad, missing and late data preserved the original speed. RSS rose by 80 KiB and collected JS heap by 138,868 bytes. Both independent installs passed 165 Blood tests. |
| [1de729f](https://github.com/kcc989/bloodsport/commit/1de729f924fd0a5f18c1f288c5d1ac9a3e70e5e9) | [Post-merge Causeway check](HANDOFF.md) | 165 Blood tests and 12 byte-identical paired traces. Another 1,000 browser trips and 100 refusals matched the baseline. The browser command took 108 s. Collected JS heap increased by 107,048 bytes with no WASM buffer growth. The installed kit passed the final audit. |
| [c887d6f](https://github.com/kcc989/bloodsport/commit/c887d6f368473926f9a023f1135359e19895ecfd) | `BLOODSPORT_FULL_TIMEOUT=1500s scripts/full.sh` | One uninterrupted pass in 755 s. All 332 core and 428 final workspace tests passed. Physics passed 15 Rust and 94 isolated Blood tests, 10,000 paired replay steps, 240 restored steps in Chromium and 271 controller frames. Relay passed route, jump, pause, audio, arrival, reset and cleanup checks. |
| [a9b348f](https://github.com/kcc989/bloodsport/commit/a9b348f765e7cc5262a28710b452c733bbe0ed1a) | [Causeway](../scripts/conformance/causeway#sustained-browser-activity) paired install and `browser.py --soak 1000` | 165 Blood tests. All 12 native and Chromium traces matched exactly. The browser repeated 731,000 ticks and 100 refusals with fixed WASM buffer sizes. Collected JS heap grew 118,024 bytes. The default solver setting lost contact for up to 11 ticks between tile swaps. |
| [b2ce07a](https://github.com/kcc989/bloodsport/commit/b2ce07af0dbb3cf9c066e7e57b434bf13bef53c1) | [Causeway](../scripts/conformance/causeway) install, `--stress`, external rebuild and kit audit | 164 Blood tests. All 106 physics and 29 navigation import names matched both manifests and archives. Substitution of an older Detour archive or removal of the height-edit permission was detected. The 731-tick trip matched on 100 replays. All 100 refused swaps and 128 budget and payload variants passed. The new speed took effect at tick 43. Corrupt data kept the old speed for a 1,074-tick trip. |
| [668d467](https://github.com/kcc989/bloodsport/commit/668d467e56471e1f882ad726ff73a6662d2df454) | [Graphics kit](SDK.md) with `commands` and `shaders` | External graphics-only workspace passed 64 Blood tests. Archive audit and byte comparison covered the new `particle_project.wgsl`. No rendering in this check. |
| [a6bd9ba](https://github.com/kcc989/bloodsport/commit/a6bd9ba04d79de36b64bcf3c54d178c18df89cb8) | `BLOODSPORT_FULL_TIMEOUT=1500s scripts/full.sh` | Uninterrupted in 952 s. All 325 default and 420 final workspace tests passed, plus 15 Rust and 93 isolated physics tests, 10,000 paired steps, 240 restored browser steps, 271 controller frames and Relay cleanup. A local commit from the GitHub archive stamped kit metadata `509111d`. Both Git trees matched `041124563b76336ab86a4e4b65e7b55705df0e92`. |
| [9cc29b7](https://github.com/kcc989/bloodsport/commit/9cc29b7b536fc4e2030ce8dac1c4d95e1f681cc0) | [Skinned motion and mirrored clipping](../examples/draw/field/stride#coverage-and-clipping), [spot cutouts](../examples/assets/README.md#directional-alpha-cutouts) | 153 Blood tests and 112 canvas comparisons within one RGB level. The empirical SwiftShader grid changed the predicted surface on all 29 previous outliers. Peak error was 0.516 px for the original projection and 0.827 px on 349,009 retained mirrored samples. Other adapters remain unverified. The 12 cutout views matched native bytes exactly. |
| [9e44d30](https://github.com/kcc989/bloodsport/commit/9e44d309e931a9ba5eb7eedb09e420128b68a909) | `BLOODSPORT_FULL_TIMEOUT=1500s scripts/full.sh` | Uninterrupted in 1,166 s on a shared host. All 321 default and 414 final workspace tests executed and passed. Physics passed 15 Rust and 91 isolated Blood tests, 10,000 paired steps, 240 restored browser steps and 271 controller frames. SDL disk audio, Web Audio, navigation, Relay and cleanup passed. Separate installed-kit runs are listed by revision. |
| [9bb0cc5](https://github.com/kcc989/bloodsport/commit/9bb0cc545f8eaffe6fb8d75870597e6906b44f4e) | [Materials and cutouts](QUICKSTART.md#imported-materials) | Fresh default and `--mask` installations passed. Both native and browser comparisons had zero byte difference. Both source audits matched after rendering. |
| [551bd88](https://github.com/kcc989/bloodsport/commit/551bd8829d94c29c22a97aaf30b0955f3f1228ae) | [Paired palette motion](../examples/draw/field/stride) via installed graphics commands and shaders | 152 Blood tests and 80 Chromium comparisons within one RGB level. CPU and compute skinning differed by at most 5.97e-8 per coordinate. The continuous projection retained 29 outliers, investigated in the later grid comparison. Browser creation and destruction counts matched for both devices per route. |
| [5d28ffc](https://github.com/kcc989/bloodsport/commit/5d28ffce37107fd50d176171f668f595255d69c6) | [Field gallery](../scripts/conformance/field.sh) | 59 Blood tests passed in the graphics-only kit. All 42 Flight comparisons matched native bytes. The initial 180 s browser limit expired on a shared host. The complete rerun took 442 s including build and native phases with a 300 s browser limit. |
| [5d28ffc](https://github.com/kcc989/bloodsport/commit/5d28ffce37107fd50d176171f668f595255d69c6) | [Crossing comparison](../scripts/conformance/crowd#one-command-comparison) | Short workflow check at 720p with other jobs active. Five Node runs and 12 browser frames per mode. All four modes matched initial and final captures and the final solver save. Bulk simulation p95 was 0.453 ms in Node (median of five p95s) and 6.770 ms in Chromium. The three GPU passes together took 1,178.611 ms p95 on SwiftShader, synchronized p95 1,253.300 ms. The small sample and contention preclude ranking strategies. |
| [5d28ffc](https://github.com/kcc989/bloodsport/commit/5d28ffce37107fd50d176171f668f595255d69c6) | [Skinned motion](../scripts/conformance/skinned-motion.sh) | 150 Blood tests and 40 canvas comparisons passed within one RGB level. Chromium created and destroyed ten buffers and ten textures over two devices. Of 332,930 projected samples, 29 differed by over one pixel, including 23 near depth boundaries. Peak X/Y differences were 31/28 pixels before modeling raster coverage. |
| [9e44d30](https://github.com/kcc989/bloodsport/commit/9e44d309e931a9ba5eb7eedb09e420128b68a909) | [Physics-only kit](../scripts/conformance/README.md#physics-without-a-renderer) | Spring, rope and BPSC4 traces matched native to Chromium exactly. Spring peak distance error against the continuous solution was 9.69 mm or less. Pendulum stretch fell from 0.679 mm at 30 Hz to 0.011 mm at 240 Hz. Pose and velocity restart differed by up to 6.85 µm in L1 position. |
| [9e44d30](https://github.com/kcc989/bloodsport/commit/9e44d309e931a9ba5eb7eedb09e420128b68a909) | [Quickstart](QUICKSTART.md) | Verified the clock edit, tick 2 queue mismatch and repaired replay. All eight material panels, including backfaces, matched between hosts. CPU interior probes differed by up to four byte levels. Afterglow reproduced landings at ticks 44 and 84 with at most one RGB level of capture difference. |
| [a0874a3](https://github.com/kcc989/bloodsport/commit/a0874a3e116e1dba19fae90385a9223b9445e86c) | [Materials](QUICKSTART.md#imported-materials) with [packed ambient occlusion](../packages/assets/TEXTURES.md#packed-ambient-occlusion) | A second independent kit including #431 passed the six-panel test in 52 s with a fresh Python environment. Native and browser bytes matched and CPU interior probes stayed within two levels. |
| [5ab61c5](https://github.com/kcc989/bloodsport/commit/5ab61c5fb0d42a6c4b365bbcc57ff90307c1d473) | [Signal Field](../scripts/conformance/README.md#compute-and-rendering-commands) | A graphics-only install passed 58 Blood tests and all 13 pages in 210 s. All 28 Transit comparisons had zero byte error on SwiftShader. The post-run SDK audit matched. |
| [5ab61c5](https://github.com/kcc989/bloodsport/commit/5ab61c5fb0d42a6c4b365bbcc57ff90307c1d473) | [Materials](QUICKSTART.md#imported-materials) | The installed `assets` and `gfx` roots with only the `lit` adapter passed ambient occlusion and emission checks. Native and Chromium pixels matched exactly. Interior CPU probes differed by at most two byte values. Rebuilding from cached samples reproduced the PNG and the source audit. |
| [00012a8](https://github.com/kcc989/bloodsport/commit/00012a861d2d192a328d4220e642977a15c95d35) | `BLOODSPORT_FULL_TIMEOUT=1500s scripts/full.sh` | One uninterrupted run in 867 s while other builds shared the host. All 311 default and 401 final workspace tests executed and passed. Physics passed 15 Rust tests, 88 isolated Blood tests, 10,000 paired steps, 240 restored browser steps and 271 controller frames. SDL disk audio, Web Audio, navigation and Relay through reset and cleanup passed. Materials, Signal Field and Afterglow ran separately. |
| [00012a8](https://github.com/kcc989/bloodsport/commit/00012a861d2d192a328d4220e642977a15c95d35) | [Independent quickstart](QUICKSTART.md) | Fresh compiler and wgpu downloads. Clock printed 2 then 3 ticks. Queue replay isolated the two affected streams at tick 2, then verified three ticks after repair. Afterglow with a new Cargo target directory took 313 s including setup on a shared host. Motion and PCM matched exactly, six captures differed by at most one RGB level, and the sunlight edit changed 15,556 pixels per host at tick 28. |
| [05abe24](https://github.com/kcc989/bloodsport/commit/05abe24444511d2eaf3805bfd66ba51dec58d7d6) | [Afterglow](../scripts/conformance/studio) and [Glider](../examples/glider) launchers | New Blood and wgpu-native downloads. Both projects passed using the same archive. Afterglow compared 1,440 motion values and 9,600 PCM samples exactly, matched six RGB pairs within one level and released its command resources and audio context. |
| [dbb101a](https://github.com/kcc989/bloodsport/commit/dbb101a72eeea16bf481aaa6ee90d6476e012ae6) | `--package gfx --gfx-adapter commands --gfx-adapter shaders` | The installed kit contains all 11 public WGSL files. The new selection shader matched the checkout byte for byte and passed the lock audit without changes to the registry. |
| [52cefe5](https://github.com/kcc989/bloodsport/commit/52cefe594da4dfc5a62217973e9feb58b02ad231) | Fresh Footwork installation after #405 | All 343 capture and trace files matched the earlier run at 69e856c byte for byte. The [additional native test](https://github.com/kcc989/bloodsport/commit/a8ab8bbb81afa6aff55d52e99e91f442c946323d) passed all 120 jump edits against this install and reproduced all six traces, palettes and tick 105 captures. |
| [2eee113](https://github.com/kcc989/bloodsport/commit/2eee113930a7eeb003de63fae0a1aad4c0f70dbf) | `BLOODSPORT_FULL_TIMEOUT=1500s scripts/full.sh` | Uninterrupted pass in 791.769 s. The core check passed 298 tests (52 executed, 246 cached). The final workspace run executed and passed all 381 tests without skips or refusals. Physics passed 15 Rust and 81 isolated Blood tests, 10,000 paired steps on each target, 240 restored steps and 271 matching controller frames. External builds and inactive cache pruning overlapped this run. |
| [69e856c](https://github.com/kcc989/bloodsport/commit/69e856c45c846896bd50bfb8db573eb924d836e3) | [Footwork](../scripts/conformance/steps) from a clean host kit | Six modes agreed across native and Chromium on all 383,040 trace and palette values and 66 RGB pairs. Independent GPU positions reproduced peak release speeds within 0.001 m/s. The editable jump, reset, both playback rates and resource cleanup passed. |
| [744d1ef](https://github.com/kcc989/bloodsport/commit/744d1efeb685a58af171e3c01d6c671d4eedf2e0) | `scripts/conformance/field.sh` | Installed command and shader adapters passed 55 Blood tests and the full Field gallery. All eight Beacon captures agreed exactly across native, Chromium and a CPU reference. |
| [f68e3f0](https://github.com/kcc989/bloodsport/commit/f68e3f0f32990437b5e4cf886dc8fe39f55c9138) | `scripts/check-sdk.sh` | Host packing, selective installation, unregistered archive additions, invalid shader paths and the external consumers passed. |
| [0bcb419](https://github.com/kcc989/bloodsport/commit/0bcb419d43f5ac60421d8cfc48932945da27fdf0) | Fresh Footwork installation after #387 | All four modes reproduced the reference metrics and captures. Timings and kit identity vary between builds. |
| [9fb72ad](https://github.com/kcc989/bloodsport/commit/9fb72ad266ce6b7e01893d6d0109e1f08f1c2ce5) | `scripts/check-sdk.sh` and `scripts/conformance/field.sh` | Orbit loaded all five installed bloom shaders on both targets. Six capture pairs agreed within one RGB8 level. Both calibration images matched the NumPy reference exactly. |
| [7ffa84e](https://github.com/kcc989/bloodsport/commit/7ffa84e29e27c3e0fbbd3a7af3e00447ddeeeca7) | `BLOODSPORT_FULL_TIMEOUT=1500s scripts/full.sh` | Uninterrupted pass in 811.452 s. All 291 core and 370 final workspace tests executed without skips or refusals. Physics passed 15 Rust and 77 isolated Blood tests, 10,000 paired replay steps per target, 240 restored steps and 271 matching controller frames. External builds and inactive cache pruning overlapped this run. |
| [cc42c94](https://github.com/kcc989/bloodsport/commit/cc42c9494fdf997f2ac131e09d4d60014680d87a) | [Footwork](../scripts/conformance/steps) | External project built from a fresh source kit. Native and Chromium agreed on 255,360 trace and palette values and all 20 RGB capture pairs. Both GPU readbacks matched CPU-deformed vertices within 6e−8 m per coordinate. Jump insertion, reset, normal and quarter-speed playback passed. |
| [7ffa84e](https://github.com/kcc989/bloodsport/commit/7ffa84e29e27c3e0fbbd3a7af3e00447ddeeeca7) | [Pulse and Lockgate installations](SDK.md#use-installed-sdl-sources) | Pulse passed 72 Blood tests, private Xvfb and Chromium live input, pause, resume, both replay directions and timing policies. Lockgate passed the native reference and six fresh plus twelve retained worker jobs with no inserted frames, stale jobs or pending work at shutdown. Both post-build kit audits passed. |
| [0841ae1](https://github.com/kcc989/bloodsport/commit/0841ae1e2772a6fa1b72fca412f0a3fdad1e0444) | `BLOODSPORT_FULL_TIMEOUT=1500s scripts/full.sh` | Uninterrupted pass in 849.900 s. All 281 core and 355 final workspace tests executed without skips or refusals. Physics passed 15 Rust and 72 isolated Blood tests, 10,000 paired replay steps per target, 240 restored steps and 271 matching controller frames. Concurrent application builds and inactive cache pruning overlapped this run. |
| [6a736b4](https://github.com/kcc989/bloodsport/commit/6a736b415d1f1f9b0cfb6190774f4b1aca8bbf38) | `scripts/check-sdk.sh` and Glider launcher | Combined inventory covers 23 selectable roots and two support packages. Reproducibility, missing adapter and damaged archive tests passed. Glider bootstrapped from a checksum-verified local compiler archive and cached Rust crates. Both tests passed, 240 packets and two image pairs matched exactly. |
| [1e916b4](https://github.com/kcc989/bloodsport/commit/1e916b4b636d85153a6b8282aa987630f3853c31) | `examples/rig-view/morph.sh --many` | 125 tests passed. Eight native and browser captures differed by at most one RGB8 level. Against the full 256-light reference, four selected lights gave mean absolute errors of 2.863 and 2.814 levels across the two poses. Sixteen gave 1.646 and 1.721. The worst individual channel still differed by 133 with sixteen lights. |
| [1e916b4](https://github.com/kcc989/bloodsport/commit/1e916b4b636d85153a6b8282aa987630f3853c31) | `scripts/conformance/sdl.sh` and `examples/animation/inspector.sh --mapping` | SDL passed 21 audio and 68 platform tests, 32 stereo blocks, two replayed edges and dummy lifecycle checks. Mapping passed 74 tests. Skipped-joint and arm comparisons at 0 and 1.4 radians reported zero native/WASM difference. This measures agreement, independent of the error from imposing joint limits. |
| [dff5407](https://github.com/kcc989/bloodsport/commit/dff54070d2ecb14d638e6b85d45ae3aa1af568db) | [External pose script](../scripts/conformance/pose.sh) against this kit | 141 animation workspace, 21 controller and three physical pose tests passed. Six handoffs at 30, 60 and 120 Hz and 81 corner cases reported zero native/browser difference. Collision limited 3 m of authored travel to 1.640169 m on both targets. |
| [dff5407](https://github.com/kcc989/bloodsport/commit/dff54070d2ecb14d638e6b85d45ae3aa1af568db) | `examples/rig-view/morph.sh --spot` | 121 tests passed. Nine paired RGB8 captures matched exactly, three visibility masks exceeded 0.982 intersection over union against 8,580 reference rays each, and the browser reported zero live buffers, textures and devices on teardown. |
| [633da33](https://github.com/kcc989/bloodsport/commit/633da33cdb9a1587a7619cc2bc7d938d9062b3d4) | [Stride release](../scripts/conformance/stride/RELEASE.md) | A fresh external install passed the SDK audit, original translation case and five rotating pose modes. All 626,880 native and browser values matched byte for byte. The caller limited peak visual tip travel from 484.3 to 125.0 mm per tick on the same physical replay. |
| [de38b38](https://github.com/kcc989/bloodsport/commit/de38b38850674797e6e327c3a9733ba6a60db796) | `BLOODSPORT_FULL_TIMEOUT=1500s scripts/full.sh` | Uninterrupted pass in 641.426 s. All 273 core and 344 final workspace tests executed with zero skips or refusals. Physics passed 15 Rust and 69 isolated Blood tests, 10,000 paired steps per platform, 240 restored steps and 271 matching controller frames. External builds ran concurrently and the compiler pruned inactive cache entries during this run. |
| [8ce9a81](https://github.com/kcc989/bloodsport/commit/8ce9a81d89abe23e96806d63051166e5b6f1473e) | [Stride](../scripts/conformance/stride) | The clean external install passed its post-build audit. Native and Chromium matched 28,800 pose values, with five pairs of projected skeleton captures. Deliberate overreach left 384 mm of peak horizontal drift. |
| [2c316a6](https://github.com/kcc989/bloodsport/commit/2c316a6c0ff22781f73e2fe400d535746d778b3d) | `BLOODSPORT_FULL_TIMEOUT=1500s scripts/full.sh` | One uninterrupted pass in 694.697 s with warm caches and concurrent external builds. Default checks passed 262 Blood tests (56 executed, 206 cached). All 331 final workspace tests executed and passed with zero skips or refusals. The physics suite passed 15 Rust tests, 67 isolated Blood tests, 10,000 paired steps per platform, 240 restored steps and 271 controller frames. |
| [6c9bcb9](https://github.com/kcc989/bloodsport/commit/6c9bcb983ba3eda47bc6859b0123623b447a8b47) | [200-body Crossing](../scripts/conformance/crowd#measurements-for-200-bodies) | Three 60-frame 1440p software runs produced identical final saves. Selecting 50 of 200 runners preserved both endpoint images and reduced uploads by 295,200 bytes per frame. Lower-rate visual sampling changed both images. |
| [2375b31](https://github.com/kcc989/bloodsport/commit/2375b31186f71779b17c6e4d3567918a821f7b79) | `BLOODSPORT_FULL_TIMEOUT=1500s scripts/full.sh` | One uninterrupted pass in 633.747 s. All 245 core Blood tests ran. The final workspace pass reported 311 passes (93 executed, 218 cached), with no skips or refusals. |
| [da2813b](https://github.com/kcc989/bloodsport/commit/da2813bfe642a4ccaedd7750e1819b977db7b823) | [Glider launcher](../examples/glider#build-test-and-capture-in-one-command) | A new external project in a directory with spaces passed both Blood tests and matched 240 packet records and two capture pairs exactly. Cargo ran offline with cached dependencies and the local pinned compiler and wgpu-native installed. |
| [1e921c7](https://github.com/kcc989/bloodsport/commit/1e921c7efffb1c7e4f6673f324aa5889b3d51c7c) | `scripts/full.sh` in two segments | Every command passed after a cache retry. All 233 default and 299 final Blood tests executed with no skips. See the run conditions below. |
| [ba88a4e](https://github.com/kcc989/bloodsport/commit/ba88a4ea634afd9f4388e8a8d5c36b96a93a119a) | [Four selective projects](../scripts/conformance/evidence/platform.json) and [Pilot](../scripts/conformance/pilot) | 810 native/WASM packets matched byte for byte. All eight RGB capture pairs matched. Three pointer positions and two device recreations passed. Rechecking the saved output passed. Pilot used the same archive with WASI SDK 25. Steering reduced contacts from 45 to zero with matching native and browser trajectories. |
| [19e6ebe](https://github.com/kcc989/bloodsport/commit/19e6ebe87e3faa2d1212b6dd612ceff5c866a83b) | [Material overrides](../examples/rig-view/MATERIALS.md) | `examples/rig-view/morph.sh --paint` passed 102 Blood tests and six native/browser comparisons within one RGB level. Detail and finish switches changed 11,463 and 25,569 pixels. This run predates the extra material maps. |
| [19e6ebe](https://github.com/kcc989/bloodsport/commit/19e6ebe87e3faa2d1212b6dd612ceff5c866a83b) | [Optional character helper](INTEGRATION.md#nested-package-boundaries) | The audited install contained only character and physics with the Rapier host. All 16 native tests executed, including asymmetric drive, turn limits and travel relative to a moving surface. |
| [1e921c7](https://github.com/kcc989/bloodsport/commit/1e921c7efffb1c7e4f6673f324aa5889b3d51c7c) | [Live morph playback](../examples/animation/playback) | `examples/animation/playback.sh --native` passed 99 Blood tests and native and browser compute comparisons at 1, 10 and 50 instances. Peak absolute error at 50 was 7.16e−7 or less on both software adapters. Native Python wgpu 0.31.1 used Vulkan. |
| [bfc4c1c](https://github.com/kcc989/bloodsport/commit/bfc4c1caafc25e13cc466a1abb12bb1b1b8963f3) | [Retained live gallery](../examples/animation/gallery#keep-an-editable-project) | A fresh mesh-only graphics install passed 96 Blood tests, native cooking, Python wgpu 0.31.1 Vulkan rendering and Chromium playback. Each of the five views changed by at least 2,690 pixels in Chromium. Native and browser image checks are independent. |
| [346c6ae](https://github.com/kcc989/bloodsport/commit/346c6aefdaa82f60d6d61a365877121d813b2cdc) | [Lighting-only](../examples/rig-view/FRAMES.md) and [commands plus effects](../scripts/conformance/README.md#compute-and-rendering-commands) | `examples/rig-view/morph.sh --frames` passed 97 Blood tests and six native/browser comparisons within one RGB level. `scripts/conformance/field.sh` matched all eight Silk captures and visible streams without installing lighting. |
| [ecbddc1](https://github.com/kcc989/bloodsport/commit/ecbddc1d628bd213c3d7bd1e534320ff75af0b4c) | [External graphics commands](../scripts/conformance/README.md#compute-and-rendering-commands) | 40 Blood tests passed. All eight Silk frames and particle records matched on both software paths. The post-build SDK audit passed. |
| [fa29a0b](https://github.com/kcc989/bloodsport/commit/fa29a0b1c45c2cde2a181bf43457254ba917b7fb) | [Four Crossing paths](../scripts/conformance/crowd#current-measurements) | Five runs of 1,200 ticks matched every runner and palette. The public gather reduced solver crossings from 201 to 52 and the median of read p95 values from 43.313 to 15.463 µs. The 1440p captures and final saves matched. Full simulation ranges overlapped. |
| [ba77189](https://github.com/kcc989/bloodsport/commit/ba771891dfcd1508d092050a771c2878ad983606) | [Crossing batch](../scripts/conformance/crowd#measured-batch-results) | Five three-way CPU comparisons ended in the same solver state. The experimental position copy took 52 crossings per tick. The 1440p browser comparison matched both endpoint images and all three saves. |
| [b18be6e](https://github.com/kcc989/bloodsport/commit/b18be6e5a9a230548c3b8945f4b9e8fda75be4c0) | [External Relay](../scripts/conformance/relay) and [module digests](../scripts/conformance/evidence/relay-external.json) | The editable install passed Blood check, three WASM builds, a rejected wrong solver signature and the Chromium route, controls, audio cue, image and teardown checks. |
| [c6d4c8a](https://github.com/kcc989/bloodsport/commit/c6d4c8a05f33c9fcc769b70c5e4e24ffc6ea141c) | `scripts/full.sh` | Passed in 695 s. All 194 default and 250 final Blood tests executed with zero skips or refusals. All 12 Rust tests passed. Native and browser controller traces, sandbox recovery, CLI templates, platform runner and Relay passed. |
| [30a43a3](https://github.com/kcc989/bloodsport/commit/30a43a3ae9c6377d5e71ce786b45d65cc2f79b1d) | [Two selective installs](SDK.md#build-two-clients-from-one-archive) | Platformer ran 18 tests and the buffered jump trace. Graphics ran 51 tests, texture decoding, C packet checks, native shader syntax checks and Chromium cube rendering. |
| [5a1692e](https://github.com/kcc989/bloodsport/commit/5a1692ee0a36adc2aa437615e8831556f5ab38e6) | [Paired Crossing](../scripts/conformance/crowd#paired-position-reads) | Identical runner data and palettes for 1,200 steps, identical final solver bytes, and identical browser endpoint pixels with 201 and 152 calls. |
| [1e4c86d](https://github.com/kcc989/bloodsport/commit/1e4c86d4d51e826bae7eb7e20ca6bdd489d8e1a1) | [Graphics starter iteration](../scripts/conformance/evidence/iteration.json) | 20 live tuning changes, 117.207 ms p95. Crossing standard and fine each passed a three-frame spatial smoke check with identical saves. |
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

The uninterrupted run at 2375b31 began and ended with the same clean Git
tree. Compiler caches and build directories were warm. Some steps overlapped
other local builds. The manual npm cache fallback worked without an override.
Portable and host source kits each reproduced byte for byte, with SHA-256
`5236ed179fc06da8f8b32ffbd52889a2371bbfe981ea960c645a60b4482fa900`
and `5b43bafd903113bfc59978426aa7ec32c39e95fc16d732f90cd8d8f40b40e214`
respectively. The run included packet and evidence rejection tests, six rig
comparisons, SDL and browser audio, browser navigation, CLI projects and
Relay. Physics passed 15 Rust tests, 64 isolated Blood tests, 10,000 paired
steps on both targets, 240 restored steps and native/browser controller,
query and mutation checks. Cargo warned about deprecated
`AtomicU32::fetch_update`. The 200-body measurements were run separately.

At 1e921c7 the initial manual run stopped at browser navigation after
687.4 s because npm could not create its cache under the read-only home
directory. The remaining script from `examples/nav-web/run.sh` through
the final workspace test ran in 231.2 s with `npm_config_cache` set to
a writable directory. Both runs used the same clean Git revision, warm
caches and concurrent builds. The combined time includes the failed
attempt and exceeds the default 900 s timeout. The current manual
runner's cache fallback was separately tested with browser navigation
and an empty project-local cache.

The physics checks included 15 Rust tests, 64 isolated Blood tests,
10,000 paired steps per target, 240 restored steps, ordered position
and pose gathers, 3,696 query verdicts and 1,408 mutation verdicts.
The graphics and physics CLI starters passed. The interactive platform
matched two 210-tick runs. Relay passed route, jump, pause, audio,
arrival, reset and cleanup. Rust warned about deprecated
`AtomicU32::fetch_update`. The new packet and matrix rejection tests
ran separately from this revision.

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

The newer material maps were checked with `examples/rig-view/morph.sh --paint`
on a local merge of [68ee00f](https://github.com/kcc989/bloodsport/commit/68ee00f80292c4148eb58f3b7ae0c3fc210e17bf)
and [4ae5b62](https://github.com/kcc989/bloodsport/commit/4ae5b62370de6d33bad0810772b170593d707d64)
with Git tree `0576a79bdcd3954f195d1314af9b8e1cfa010faa`. The installed
lit adapter passed all 102 Blood tests. Six native/browser scenes stayed
within one RGB level. The test exercised the metallic-roughness and
emissive maps, deliberate device replacement and cleanup.

The [Glider rule change](../examples/glider#change-the-relaunch) was also
tested in a copy of the installed project at ba88a4e with
`CARGO_NET_OFFLINE=true` and cached dependencies. Both application tests
passed after rebuilding. At tick 90 the horizontal speed change affected
2,025 RGB pixels in Relaunch and zero in Land. Native and browser captures
remained identical in both scenarios.

The four-project run at ba88a4e used warm caches. Its 182.7 s includes
building and checking all four apps under load. It runs outside default CI.
At this revision `scripts/check-reuse.py` verified 51 directories, the
vendored Bloodshot source tree matched the locked Git tree and all 67
Cargo and npm license declarations matched the generated inventory.

The older [selection report](../scripts/conformance/evidence/matrix.json) uses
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
19.1.7, SDL2 2.32.4 development files, Rust and Cargo 1.101.0, Node 24.22.3,
Playwright 1.62.0, Pillow 13.0.0 and Chromium 156.0.8078.79 at
`/usr/bin/chromium`. Install the Rust `wasm32-unknown-unknown` target.
The optional `scripts/bgpu.sh` installer compiles the
[pinned native graphics library](../examples/draw/README.md#native-offscreen-check)
with the bootstrapped Blood. It needs network access on first use. The native Vulkan
loader needs an ICD. The tested software path used Chromium's SwiftShader.

For a Debian 13 development host, install the following system packages
with your package manager. Ensure Node 22+ and rustup are on PATH
separately. The Rust commands below set the version for this shell. The
Python environment lives outside the checkout. Use Python 3.11+ for
the pinned Pillow wheel.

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
scripts/bgpu.sh
export WGPU_HOME="$PWD/.tools/bgpu-v0.1.4"
export VK_ICD_FILENAMES=/usr/lib/chromium/vk_swiftshader_icd.json
BLOODSPORT_FULL_TIMEOUT=1500s scripts/full.sh
```

Use an installed Vulkan ICD if the Chromium package omits SwiftShader.
`scripts/full.sh` does not require a native window. A real desktop or virtual
display is needed for the separate SDL window tests. The bootstrap script
also recognizes Linux arm64 and macOS arm64 compiler archives. The native
integration commands and installer here target Linux x86-64 only. The first run downloads
the Cargo dependencies. Run from a clean tree
with the Blood cache outside the repository. For individual commands below,
use `export PATH="$PWD/.tools/blood:$PATH"` and the same host environment.
Each browser test uses a disposable local fixture.

## What the checks cover

| Area | Reproduce from the root | Scope and limits |
| --- | --- | --- |
| Composition | `scripts/check.sh`, then `python3 scripts/check-independent.py` | Native courier loop in an eight-member workspace. The top-level packages typecheck together without extras, tools, examples or a global world. Nested physics adapters have separate checks. The separate `scripts/check-sdk.sh` extracts a local source archive and runs a one-package client. |
| External source kits | [Run the standalone matrix](../scripts/conformance/README.md#run-the-selection-matrix) | Four external Linux and WASM applications with distinct dependency sets and selected graphics adapters. Indexed recovery after explicit device destruction. Separate from `scripts/full.sh`. |
| Navigation and animation | `blood run nav_demo.main` and `blood run demo.main` after default checks | Obstacle routing, disc avoidance, replanning, Bloodshot poses, deformation and caller-owned draw records. |
| Browser navigation | `examples/nav-web/run.sh` | All functions of the navigation module under Chromium. `portable.sh` compares them with a native program. |
| Combined scene | `examples/interactive-platform/build.sh`, `node examples/interactive-platform/test.mjs`, then `python3 examples/interactive-platform/check_web.py` | Rapier with keyboard, pause, resize, touch and WebGPU canvas checks. No physical controller or display. |
| Relay | `examples/relay/build.sh` and `python3 examples/relay/check_web.py` | U-shaped planned route, physical jump, application gate, skinned rendering, optional Web Audio source scheduling and reset. |
| Replay | `python3 tools/cli/test_cli.py` and `python3 tools/cli/test_adapter.py` | Native record, restore, inspection and mismatch handling. |
| Native graphics | `examples/draw/build.sh`, then `python3 tools/cli/test_capture.py` | bgpu offscreen readback and comparison on software Vulkan. No physical GPU timing or window presentation. |
| Browser graphics | `python3 examples/draw/check_web.py` after draw build | WebGPU canvas pixel checks and pointer movement in Chromium. |
| Skinned mesh | `examples/skin/build.sh` and `python3 examples/skin/check_web.py` | Native skinning and a 10,280-vertex indexed WebGPU fixture. Browser pixel checks use software Vulkan. |
| Rig batches | `examples/rig-view/build.sh`, `examples/rig-view/native.sh`, then `python3 examples/rig-view/check_web.py --compare` | Lit 1, 10 and 50 instance poses with shadows. Compares native readback with browser scene pixels. |
| Rail recorder | `python3 tools/cli/rail/test_console.py` | Requires Chromium. A scripted take without a window, its replay from the checkout and from an installed recorder, and the recorder checks. |
| Local recording | `python3 tools/cli/test_record.py Local` | Requires Pillow. Sessions, presets, breakpoints, paced and pipelined sequences, refusals and stop signals with a small player. |
| SDK commands in Blood | `blood test tools/cli/app` and `python3 tools/cli/test_api.py` | Blood program. API packages, search and symbols, command routing, project registration, isolated copies, benchmark workloads, fuzz inputs, sample differences, search orders, audit registrations, inputs and reductions, deleted commands, project schemas, public objects, presets, evidence pages and pictures, picture differences, edges and masks, native captures, time limits, recording requests and player responses, session exports, solver contacts, recorder folders, preset sweeps, exact means, trace steps, breakpoints, refusals and the diagnostics report. |
| Independent projects | `python3 tools/cli/test_projects.py` | CLI creates the minimal and observable templates outside the SDK checkout, then checks, tests and benchmarks it. It also checks the input, exit code and interrupt of a native program. The native example has no replay dependency. |
| Graphics and physics starters | `python3 tools/cli/test_portable.py` | Build native and web exports in temporary projects. Check exported native symbols and Chromium canvas response to input. |
| Input | `python3 scripts/check-platform.py` | Chromium key edges, focus, touch, resize, pointer lock and shutdown. Physical controller hardware untested. |
| Audio | `examples/audio-sdl/run.sh`, `BLOOD_SOURCE="$PWD/vendor/blood" examples/audio/run.sh`, then `python3 examples/audio/browser.py` | SDL dummy and disk drivers, native stereo PCM, offline Web Audio gain and stop, and a streamed buffer test that intentionally exercises underruns. No speakers or latency measurement. |
| Physics | `examples/physics/verify.sh --web`, then `python3 examples/physics/browser_test.py` | Native Rapier and Chromium WASM replay. Paired runs check repeatability within each target. No cross-platform bitwise guarantee. |

The manual suite also builds the indexed GLB example and runs
`python3 examples/mesh/check_web.py`. Its native path validates decoded
packets. The indexed renderer runs in WebGPU. macOS, Windows, Safari and
Firefox are outside this matrix.

## Measure iteration

With Blood, Node and the browser dependencies above, run
`python3 scripts/conformance/iteration.py "$(mktemp -d)/iteration.json"`.
This creates a temporary graphics starter with a new compiler cache and
times three public CLI builds, including packaging. In the [recorded run](../scripts/conformance/evidence/iteration.json)
the cold build took 71.749 s. An unchanged build took 0.514 s and a
source edit took 1.160 s. Only the edited WASM digest changed.
The test then wrote 20 alternating scales to the tuning file and requested
each reload through one live CLI process. Each acknowledgement had to show
the next revision, a later frame and the expected radius. The longest
write-to-reply interval was 175.463 ms. These times include concurrent
build load and exclude display latency and the initial toolchain download.

## Which evidence applies to a release

The [acceptance targets](SPEC.md#12-acceptance-criteria-and-performance-targets)
apply to specific fixtures and platforms. These observations cover Linux
x86-64. Original SDK licensing remains undecided.

Independent package installs, two application-owned update models and
same-settings physics replay **passed their Linux fixture checks**.
**Measured misses** include full-trace planted drift and software
frame time. **Still open** are real-device graphics and input latency,
sustained distinct capture cadence and M4 Pro frame budgets. The
[combined benchmark](../scripts/conformance/crowd#one-command-comparison)
separates simulation time from GPU work and synchronization.

| Fixture | Evidence | Remaining check |
| --- | --- | --- |
| Minimal graphics | Native and browser readback, resize and cleanup on software adapters | Repeat on physical devices. |
| Independent use | Physics-only and graphics-only CLI templates plus [external Relay](../scripts/conformance/relay) ran without a world package. | Check additional host platforms. |
| Streaming | [Causeway](../scripts/conformance/causeway) bounds resident tiles, simultaneous bodies and supplied bytes. Refused tile swaps preserve the old route. | Source geometry stays resident. The default range test suspends on replies. The [overlap test](../scripts/conformance/causeway#overlap-delivery-with-simulation) keeps stepping during pace delivery. Check concurrent geometry loading, longer memory trends and varied terrain. |
| Custom world | [Custom storage](../examples/custom-world) and [optional slot storage](SDK.md#build-two-clients-from-one-archive) run application-owned updates. | Exercise larger application data sets. |
| Physics | Same-backend 10,000-step replay, [solver gathers](../packages/physics/GATHER.md), restored continuation, collision, filter, CCD, query and destruction tests, plus [sensor traces](../scripts/conformance/sensing.sh) | Revalidate for every shipping solver version and settings. |
| Animation | [Two rigs](../examples/animation/lock#observations) had reachable corrected peak errors of 1.95e-7 and 1.43e-7 m. [Stride](../scripts/conformance/stride/RELEASE.md) measured 74.6 mm horizontal and 97.5 mm 3D RMS across all 205 full-weight goals, including 28 beyond reach. | [Footwork](../scripts/conformance/steps) held 72 reachable boot observations to 5.7 mm 3D RMS with full IK, rising to 109 mm with all 30 overextended observations included. Early release with a root speed limit reduced peak boot release speed from 24.25 to 16.37 m/s but increased overall drift to 233 mm and shortened travel by 310 mm. Both stress traces miss 3 cm. Verify attachment error (2 cm), invalid transforms and planted drift on representative blended clips with authored releases. |
| Single character | Skinned samples and software captures | Test 1440p on Apple M4 Pro at fixed quality for 60 Hz, p95 ≤16.67 ms and the 120 Hz stretch goal. |
| 50 characters and bodies | [Crossing](../scripts/conformance/crowd) separates CPU, GPU passes, bridge calls and allocations. The [solver-owned gather](../scripts/conformance/crowd#current-measurements) reduced calls from 201 to 52 per step. In a 60-frame 1440p software run, simulation p95 was 2.335 ms and synchronized frame p95 was 1,196.785 ms. This missed 60 Hz. | Run the [Apple comparison](../scripts/conformance/crowd#apple-silicon-hardware-run) and measure native presentation separately. |
| Input | Interactive controls, input edges and replay | Measure event-to-visible-response within two display frames under load. |
| Capture | Sampled image parity and [distinct-image and deadline checks](../tools/cli/players/README.md#pipeline-terrain-canvas-readback) | Verify sustained 30 and 60 distinct frames per second on the reference workload. |
| Resource lifetime | [1,800.406 s browser soak](../scripts/conformance/LIFETIME.md), 1,603 releases, separate 200 native cycles and indexed device recreation | Combine resize and loss with a hardware soak. Track driver memory and process residency. |
| Iteration | [Warm tuning](#measure-iteration) stayed below 3 s across 20 changes. Cold and incremental CLI builds measured separately. | Check representative larger projects. |
| Merge checks | [Core job](https://github.com/kcc989/bloodsport/actions/runs/52234535907) passed in 75 s. The [launcher change](https://github.com/kcc989/bloodsport/actions/runs/52245338732) passed in 55 s. Full integration and soak checks run manually. | Monitor the two-minute budget as packages grow. |
