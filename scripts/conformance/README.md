# Native and browser graphics conformance

For a persistent project with only `assets`, `gfx`, the `lit` adapter and
the shared `bloodshot` dependency, run
[`scripts/conformance/materials.sh ../my-paint`](../../docs/QUICKSTART.md#imported-materials).
This opt-in check imports Khronos material ranges and compares shader results
on Linux and Chromium. [Afterglow](studio) adds animated skinned geometry,
input, physics and audio using its own shader passes.

For [cooked animation, audio, input and steering clients](SERVICES.md),
see the separate four-application service matrix.
[Stride](stride) compares native and browser foot placement on moving supports with a standalone physics and animation install.

[Build and edit Glider](../../examples/glider/README.md) from one
local source kit. To test another trusted app, supply its directory as
the first argument to `build.py`. Use a new directory as the second
argument. Omitting `--archive` packs the SDK from committed HEAD.
Application sources come from the supplied directory, including local edits.

The [minimal fixture](minimal) shows the input format. Provide top-level
Blood files with a package manifest, an optional `package.web` for WASM
linker flags, and `conformance.json`. Use a package name distinct from
the SDK packages. Declare each selected package
directly in the app. Both graphics profiles require `gfx`. The separate
[steering profile](pilot/README.md) takes only `bloodsport.nav` and
`physics` and needs no graphics host. Allow FFI when linking physics.
The builder checks both target graphs against the installed lock with
the Blood CLI.

## Triangle adapter

- Export `trace_abi() -> u32`. The upper 16 bits must be 1. The low
  16 bits are the minor revision, currently 0.
- Export `trace_run(mut output: [gfx.Triangle], scenario: u32) -> u32`.
  The host owns the slice and passes capacity in **records**. Use the
  generated C header on Linux. In WASM the pointer and length are i32
  values in application memory. Do not hold the slice beyond the call.
- Produce exactly `frames` records (1–4096). Return the count on success.
  The scenario index starts at zero and follows the order in the JSON.
  Reject an unknown scenario or short buffer with zero and no writes.
  Reset state on each run and free any host resources before return.
- Use the [graphics contract](../../packages/gfx/lib.blood) at 640×400.
  Each 64-byte record contains six pixel coordinates, twelve half-precision
  color channels and four reserved words. The application chooses its clock,
  data and simulation. The viewer replays the resulting packets at 60 Hz.
- Each of 1–32 scenarios provides a label, one zero-based capture tick
  and an `expect` array of `[tick, coordinate, minimum, maximum]` inclusive
  bounds. Coordinate 0 is vertex 0 X, 1 is vertex 0 Y, through vertex 2 Y
  at index 5. Use these assertions to catch mistakes shared by both builds.

## Evidence and limits

The checker rejects short-buffer writes, invalid scenarios, unexpected
counts, nonfinite coordinates, changed guard bytes and nonrepeatable draws.
It compares every native and WASM coordinate to 0.001 pixels, checks
color and reserved bytes exactly, then compares one actual render per
scenario to one RGB level. A triangle capture must have more than 16 distinct
colors. The provided fixtures use interpolated colors. Native rendering
uses the installed wgpu-native pass and the browser uses WebGPU. The
check also drives playback and verifies its final frame.

A passing run writes `report.json` with SDK revision, archive digest,
artifact hashes, adapters, packet hashes and errors plus per-scenario PNGs.
Use a fresh output directory for each build. The checks validate this
selected ABI. They do not establish parity for arbitrary shaders, multi-pass
scenes, frame timing, physical driver faults, audio or cross-platform solver saves.
The host invokes trusted local binaries. Source hashes identify inputs
and detect changes but provide no publisher authentication.

## Indexed draw lists and recovery

Follow the [Linux host prerequisites](../../docs/VALIDATION.md) for Blood,
Clang, wgpu-native, Chromium, Playwright and Pillow. Set `WGPU_HOME` to the
wgpu-native prefix and put Blood on PATH. This profile needs no Rust build.

```sh
dest=$(mktemp -d)
python3 scripts/conformance/build.py scripts/conformance/mobile "$dest/app"
python3 scripts/conformance/check.py "$dest/app"
python3 -m http.server 8000 --bind 127.0.0.1 --directory "$dest/app/web"
```

Open http://127.0.0.1:8000 in a WebGPU browser. Scrub or play a rotating
three-part mobile, then choose **Recreate device**. The app deliberately
destroys its device. A loss callback pauses playback and reconstructs the
draw list, depth target, mesh and materials on a fresh device. It redraws
the selected packet without rerunning the simulation. The native checker
reopens the entire offscreen device and compares two RGBA readbacks. The
browser checker compares canvas pixels before and after each recreation,
then checks the native result within one RGB level. Indexed captures need
at least four colors. Recovery assumes another device can be acquired.

The [mobile fixture](mobile) needs only `bs_scene`, `bs_math` and `gfx`.
Its application owns the clock, parent links, winding, poses and materials.
It uses the installed draw-list adapters and shader. Its original geometry
consists of six axis points shared by three instances of one octahedron.

To use another application set `"profile": "indexed"` in the JSON. Keep
the triangle scenario and capacity rules. Export `trace_abi` with major 2,
`trace_size() -> u32` returning 504 and `trace_run` accepting a mutable
slice of your package's C-layout `Frame`. The native compiler verifies
field offsets against the generated header. All words are little-endian.

| Byte | Field | Type |
| --- | --- | --- |
| 0 | pass | gfx.DrawPass |
| 96 | draws | [gfx.Draw; 3] |
| 288 | colors | [gfx.Solid; 3] |
| 336 | xyz | [f32; 18] |
| 408 | indices | [u32; 24] |

Each expected coordinate indexes the 48 words starting at draws. Within
each 16-word draw, indices 4–15 hold three affine rows. The checker compares
all float words within 0.001, checks draw and index integers exactly, and
rejects out-of-range geometry. This is a fixed conformance fixture, not
an instance limit on the renderer.

The [indexed report](mobile/report.json) records the complete artifact
hashes from commit `fab6a8138c965442c1d85882f8b51fb48232d3f5` on the
[Debian software-rendering setup](../../docs/VALIDATION.md). Both 120-frame
scenarios matched byte for byte across Linux and WASM. The two 640×400
captures matched exactly, including after device recreation at ticks 12
and 47. The captures used SwiftShader on both sides.

## Run the selection matrix

With the [full Linux prerequisites](../../docs/VALIDATION.md) including Rust
and its WASM target, start in a clean SDK checkout. Use a fresh destination.

```sh
dest=$(mktemp -d)
python3 scripts/conformance/matrix.py "$dest/proof"
cat "$dest/proof/matrix.json"
python3 scripts/conformance/matrix.py "$dest/proof" --verify
```

The command packs the committed SDK once. It builds and runs Sweep (graphics
alone), Edges (graphics and pointer input), Mobile (graphics with scene transforms) and Glider (graphics with
physics and animation) in separate external workspaces. The application
and harness sources come from the clean working tree. Each install
selects only the triangle or indexed graphics adapter. The matrix runs
the installed checker and Glider's Blood tests. Each build and check has
a timeout. A failed run leaves intermediate logs on the console and keeps
the project files for inspection.

The summary requires the same SDK revision and archive digest in all locks
and reports. It checks the expected package and host sets, zero capability
grants, and FFI permission only for physics. It records exact byte equality
separately from the [float tolerances](#evidence-and-limits). Inspect each
application's `report.json` and PNG files for the individual comparisons.

The summary also records the native adapter description, Chromium version,
browser adapter, host architecture, compiler versions and wgpu-native
library digest. `--verify` recomputes the archive and project hashes without
rebuilding or executing those projects. It covers the app, SDK, web files,
native library, header, capture tool, harness, report and paired PNGs.
It excludes build caches and transient raw readback. Check before editing,
or copy a project to another folder to experiment. Preserve an independent
copy of the summary if you need a baseline. Local hashes detect changes,
but cannot authenticate a publisher or prove display performance.

Run `python3 scripts/conformance/test_matrix.py` for the graph and evidence
rejection tests without building any applications. The manual suite also
runs `python3 scripts/conformance/test_check.py` for triangle and indexed
packet errors. That test imports Pillow and Playwright but opens no devices.

## Physics without a renderer

Run from Linux x86-64 with the [compiler prerequisites](../../README.md#run-the-first-example),
Cargo, Rust with the WASM target, Playwright and Chromium. Neither wgpu-native
nor SDL is required. Choose a fresh path outside the checkout.

```sh
scripts/conformance/radial.sh ../my-radial
```

The installer builds the existing [springs](../../examples/physics/spring.blood),
[ropes](../../examples/physics/rope.blood) and
[portable scene](../../examples/physics/radial.blood) against only
`--package physics`. The project includes its own `app/`, a locked solver,
`libtrace.so`, two WASM modules and `radial.bpsc`. The installer compares
source audits before and after the build. The application decides when to
step and how to recreate a body. There is no world package or scheduler.

To rerun after editing the app, keep Blood and Clang 19 on PATH. The Python
checks use the same independent oscillator and rope references as the
in-tree examples. Chromium runs the WASM consumers on loopback.

```sh
export PATH="$PWD/.tools/blood:/usr/lib/llvm-19/bin:$PATH"
(cd ../my-radial && python3 rebuild.py && python3 check_radial.py)
```

[Version 4](../../packages/physics/GRAPH.md#version-4-spring-and-rope-links)
records joint settings, geometry and contact rules. A fresh world given
the same pose and velocity can diverge because cached contact state is
absent. Use a solver checkpoint when exact supported continuation matters.

## Compute and rendering commands

Run `scripts/conformance/field.sh` with NumPy, the Linux graphics prerequisites
and Chromium at `/usr/bin/chromium`. It packs and audits a fresh graphics-only
installation with `--gfx-adapter commands --gfx-adapter shaders`.
A separate temporary workspace contains the existing
[Signal Field](../../examples/draw/field) applications and links only the
installed packages, adapters and pinned vendor files. The applications own
their pass order, palette and scene shaders. The kit provides the reusable
shadow, particle, decal and [scene-linear bloom](../../examples/draw/field/ORBIT.md)
WGSL. Orbit loads five bloom files and the shared shadow shader from the
installation, checks the scene and compares the glow to a NumPy calibration.
[Glow](../../examples/draw/field/GLOW.md) loads the linear composition
shader and checks one, two and three levels against an HDR reference.
[Beacon](../../examples/draw/field/INK.md) uses the installed outline
shader and shadow transfer function for depth contours.
[Pond](../../examples/draw/field/POND.md) adds picking and selection outlines.
[Span](../../examples/draw/field/SPAN.md) checks spatial anti-aliasing and
[Transit](../../examples/draw/field/TRANSIT.md) exercises temporal history and cuts.
[Flight](../../examples/draw/field/FLIGHT.md) reads the installed motion
shader and supplies two corresponding mesh poses. It checks morph motion
and history resets. Skeletal pose correspondence remains application work.

To test a skinned mesh with the same commands and shaders, run
[`scripts/conformance/skinned-motion.sh`](skinned-motion.sh) with the same
tools and Pillow. The script prepares the
[CC0 Knight](../../examples/rig-view/CHARACTER.md) from `target/Knight.glb`
or downloads and verifies it. This separate installation adds `animation`
and `assets`, pulling in `bloodshot`. The
[graphics Stride example](../../examples/draw/field/stride) supplies
two sets of vertex positions for the motion pass. Compare CPU skinning
with the installed `motion_skin.wgsl` compute shader using paired palettes. The check compares native
readback, a NumPy projection and browser output after device recreation.
This tests temporal reconstruction separately from the
[foot-placement example](stride). No solver or optional world is needed.

The application scripts compile Blood
to Linux and WASM using the installed command adapters. They compare native
and browser output after movement and two resource rebuilds, check samples
against a CPU reference and count browser buffer and texture destruction.
A second source audit verifies the installation stayed unchanged. The
script removes its temporary files at exit. The gallery browser phase has
a separate 300-second budget. It does not run in default CI.

At [ecbddc1](https://github.com/kcc989/bloodsport/commit/ecbddc1d628bd213c3d7bd1e534320ff75af0b4c),
the kit digest was `ddfa77b67e690df5d80d951356d2e8524a23f6def509b9c9012f9196441d8796`.
The installed extractor reproduced the sampler and 40 Blood tests passed.
All eight [Silk](../../examples/draw/field/SILK.md) captures matched on
wgpu-native 29.0.1.1 and Chromium 156 using SwiftShader. The visible
counts were 79, 77, 0, 0, 0, 79, 74 and 0. Native and browser records
matched the CPU oracle. These comparisons cover software rendering.

At commit `4a96c1c61a161604c438e7bad276d2f6b919feef`, all four captures matched
on SwiftShader. The browser created and destroyed six buffers and three
textures over four submissions. This exercises explicit resource release
within one device. The indexed profile tests device recreation separately.

## Simulation and graphics together

[Afterglow](studio) builds an editable external project with six selected
capabilities. Scrub a CC0 run cycle, edit a jump, hear the solver contact
and compare HDR lighting and depth outlines in paired reference captures.

[Footwork](steps) runs a single animated character through two reversals,
a jump and a fast landing. Compare six policies on one input tape.
Five share a solver trace. The sixth limits requested root travel when
a planted leg approaches its reach. Inspect boot drift and release speed
in the browser. [Installed host checks](../../docs/SDK.md#use-installed-sdl-sources)
exercise SDL with the existing Pulse and Lockgate clients.

[Crossing](crowd) installs animation, assets, graphics and physics from a
single host archive. It checks ground contacts, root motion, two canvas
captures and timestamp queries at 2560 × 1440.

## Repeated teardown

The [lifetime checks](LIFETIME.md) run Signal Field repeatedly in one Linux
process and in Chromium. They report resident memory and JavaScript heap
samples separately, check resource counts and compare actual readbacks.
