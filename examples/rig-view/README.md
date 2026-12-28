# Survey crew

See the [graphics gallery](../draw/GALLERY.md) for visual previews of the mesh and command examples.

See [profiling 50 and 200 animated characters](CROWD.md) for headless Linux and Apple Silicon commands and optional pass timestamps.

See [incremental rig updates](REUSE.md) for the installed SDK comparison of moving poses and camera orbits.

See [all-source lighting](FULL.md) for optional opaque shading with up to 256 local lights.

See [light budgets](MANY.md) and [material range lists](RECEIVERS.md) for selecting sources from larger scenes.

See [local lights](LAMPS.md) and [spotlight shadows](SPOT.md) for caller-selected lighting.

See [height fog](FOG.md) for optional linear in-scattering on opaque materials.

See [camera detail](PIXELS.md) for projected size, hysteresis and full-resolution shadows.

See [shared local poses](MOVING.md) for animated crowds with repeated deformation inputs.

See [camera redraw](DENSE.md) for paused scenes, stage timings and full versus retained submissions.

See [continuous pose bounds](DYNAMIC.md) for blended poses, moving cameras, mixed geometry detail and adaptive selection.

See [visibility and palette compaction](COMPACT.md) for shadow-safe selection and native/browser measurements at 50, 200 and 1,000 animated instances.

See [surface materials](MATERIALS.md) for GGX and stepped diffuse shading, normal mapping, index range overrides and GPU device recreation.

See [surface frames](FRAMES.md) for GPU normal and tangent offsets under nonuniform scale. See [morph targets](MORPH.md) for per-instance shape weights, CPU comparison, GPU readback and the standalone SDK test.

See [cooked runtime](COOKED.md) for verified BMAS mesh, clip and material loading in both hosts.

See [Studio](STUDIO.md) for skinned normals, point lighting, particles, pass timestamps and the Apple Silicon benchmark.

See the [CC0 humanoid, material API and stage profile](CHARACTER.md) for the textured path.

A two-second GLB animation with 11 joints, 10 rotation tracks, inverse binds,
a blended waist and a shared index buffer. The application samples 120 poses
at load through `assets.load_skin` and `animation.sample_skin`. Each frame
it packs world-space joint transforms and uploads only visible palettes.
A compute pass skins the vertices. The optional CPU route uses
`animation.skin_positions`. Instances use different clip phases. Both
renderers execute the same [WGSL](../../backends/gfx-web/lit.wgsl), including
a 1024² light-space depth map, nine shadow comparisons and camera depth.

![Browser with shadows](evidence/right.png)

## Run

After `scripts/bootstrap.sh`, run from the repository root with Linux x86-64,
Python 3, Clang 19 and LLD.

```sh
examples/rig-view/build.sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory target/rig-view/web
```

Open http://127.0.0.1:8765 with WebGPU. Move to orbit. Click the canvas to
pause and scrub horizontally, then click to resume. Press S to toggle
shadow visibility and use the buttons to select 1, 10 or 50 instances.
The original robot GLB is generated locally by `fixture.py`. The example
maps the U coordinate to a five-color palette. Surface normals come from
world-space derivatives for a faceted appearance.

For native rendering set `WGPU_HOME` to the absolute
[bgpu prefix used by draw](../draw/README.md). An offscreen run
produces 12 frames under `target/rig-view/robot-gpu-1024` in tightly packed 960×540 RGBA8.
The following optional comparison needs Linux Chromium, Playwright and Pillow.

```sh
examples/rig-view/native.sh
python3 examples/rig-view/check_web.py --compare
```

The browser check sends pointer, button and keyboard input to the page.
It measures pose and shadow differences and compares six full-page captures
to native pixels in rows 80–474, excluding the browser labels. The maximum
observed channel difference was one on SwiftShader. Omit `--compare` for
the browser alone. [Native](evidence/native-right.png) ·
[Opposite pose](evidence/left.png) · [Shadows disabled](evidence/flat.png) ·
[50 robots](evidence/50.png)

## Native window

With the same `WGPU_HOME`, SDL2 development headers and an X11 or Wayland Vulkan
driver, run `examples/rig-view/native.sh --window` after building. The window
uses the [platform bridge](../../backends/platform-native/surface.h), configures
a surface-compatible adapter and presents directly. Only the depth attachment
and surface configuration change on resize. There is no per-frame readback.
A lost device or surface requires restarting this example.

Move horizontally to orbit. Left-click to pause, then move to scrub.
Click again to play. Press 1, 2 or 3 for 1, 10 or 50 robots respectively,
S to switch shadows and Escape to exit.

The optional X11 check needs XTest, xwininfo, Pillow, Xvfb and a presentation
driver such as Mesa llvmpipe. It sends real pointer and key events inside a
dedicated virtual display. Do not aim it at an existing desktop.

```sh
xvfb-run -a -s "-screen 0 1024x768x24" sh -c 'RIG_XVFB=$DISPLAY python3 examples/rig-view/check_x11.py'
```

The [window capture](evidence/window-right.png) comes from X11 pixels.
The check exercises play, a stable paused image, pose changes, shadows,
50 instances, resize to 640×400 and shutdown. This run used Mesa llvmpipe
25.0.7, SDL 2.32.4 and Xvfb 21.1.16. For Wayland, install
Weston 14 with the X11 backend, kiosk shell and Pixman, plus xvfb-run and
xauth. Run `examples/rig-view/check_wayland.sh` after building. This creates
its own Xvfb and private Wayland socket. SDL connects to Weston via Wayland.
The test reads the nested compositor output after pointer, button and key
events. It checks motion, pause, scrub, shadows, the crowd, culling, Home and
clean exit. It skips resize and client titles in kiosk mode. The tested
compositor was Weston 14.0.2 on llvmpipe. Physical displays remain unverified.

## Apple Silicon build

The Cocoa branch of the [bridge](../../backends/platform-native/surface.h)
creates one SDL Metal view per window on demand. The wgpu surface borrows
its CAMetalLayer. Release the surface before closing the window. Closing
destroys the view first. Bloodshot’s `src/mac/metal_shared.m` owns its own
device and queue and `src/mac/canvas_mac.m` targets offscreen rendering.
This example keeps device selection in wgpu and uses the existing indexed
passes and Bloodshot instance helper.

For the **unverified on-device smoke test**, use macOS 15+ on arm64 with
Blood 0.0.25, Python 3, Xcode command line tools and LLVM Clang 19 on PATH.
Point SDL_FRAMEWORKS at the folder containing SDL2.framework from
[SDL 2.32.4](https://github.com/libsdl-org/SDL/releases/tag/release-2.32.4).
`scripts/bgpu.sh` builds the native graphics library for WGPU_HOME.

```sh
scripts/bgpu.sh
export SDL_FRAMEWORKS=/path/to/frameworks WGPU_HOME="$PWD/.tools/bgpu-v0.1.4"
examples/rig-view/metal.sh
```

Expect the animated robot. Test pause, scrub, S, 3, resize, then Escape.
Keep the library locations intact because the binary uses local rpaths.
Cocoa input, Metal presentation and Retina scaling have not run on hardware.

Linux cross-check with the same Mac dependencies, LLVM 19 including
ld64.lld, and Zig 0.14.1 libc headers and libSystem stubs (no Apple SDK)
produced an arm64 Mach-O executable and Blood dylib with resolved symbols.
The second check below uses Linux SDL2 headers and doubles for Metal and
wgpu to test layer failure, retry, reuse, two windows and teardown.

```sh
ZIG_LIBC=/path/to/zig/lib/libc examples/rig-view/metal.sh --build
clang -std=c23 -Wall -Wextra -Werror -DSDL_VIDEO_DRIVER_COCOA=1 \
  -Ibackends/platform-native -I"$WGPU_HOME/include" examples/rig-view/check_metal.c \
  backends/platform-native/window.c -lSDL2 -o target/rig-view-metal/check-metal
SDL_VIDEODRIVER=dummy target/rig-view-metal/check-metal
```

## Skinning and scene selection

The default is the original 224-vertex robot with compute skinning. Choose
the [animated shell](../skin/fixture.py) to exercise a denser indexed mesh
with 17 joints and blended weights. The shell is a synthetic geometry load.
Its material, hierarchy and shading costs differ from those of a detailed
character.

| Option | Browser query | Native environment |
| --- | --- | --- |
| Full shell, 10,280 vertices and 20,480 triangles | `?mesh=shell` | `RIG_SHELL=1` |
| Reduced shell, 1,300 vertices and 2,560 triangles | `?mesh=shell&lod=1` | `RIG_SHELL=1 RIG_LOD=1` |
| CPU reference path | `?skin=cpu` | `RIG_CPU=1` |
| 512² shadows | `?shadow=512` | `RIG_LOW=1` |

Options compose. For example, open
http://127.0.0.1:8765/?mesh=shell&skin=cpu&shadow=512 or run
`RIG_SHELL=1 RIG_CPU=1 RIG_LOW=1 examples/rig-view/native.sh --window`.
Use Left and Right to pan and Home to recenter. The application tests
conservative spheres including shadow reach against the camera planes,
then compacts surviving poses into one batch. The 4.5-unit radius before
instance scaling is specific to the authored clips. Other callers must
provide bounds appropriate to their geometry and light.

The optional reduced topology selects every fourth ring and every second
radial sample from the shell. It preserves selected bind positions and joint
weights. This is a load-time option for this grid only. No automatic mesh
simplification, runtime LOD transitions or reduced CPU baseline are used.

![50 full-density shells in WebGPU](evidence/shell-browser.png)

The [SDL window capture](evidence/shell-window.png) uses the same
full-density asset. For the isolated window test above, set `RIG_SHELL=1`
and `RIG_LOW=1` before running `xvfb-run`.

## Matched measurements

```sh
examples/rig-view/compare.sh
```

This command rebuilds the example, checks both full-density routes and
the optional reduced GPU route, and writes `target/rig-view/timings.json`.
It requires the native and browser prerequisites above. To reproduce the
recorded software driver use the Chromium SwiftShader Vulkan ICD for native
wgpu as well. The comparison checks 12 complete native CPU/GPU frame pairs,
six browser CPU/GPU pairs and 12 native/browser pairs. It excludes page
labels from the latter two comparisons. A channel difference above one
fails the test. Different drivers may round or rasterize edges differently.

Each cell is p95 milliseconds from 40 measured frames at 960×540 after
warmup, with camera depth and 512² shadows enabled. Native completion
includes the Blood call, encoding, submission and blocking device poll.
Browser interval is elapsed time between animation callbacks. Browser
completion includes queue backlog and JavaScript callback scheduling.
Neither timing isolates GPU execution. These software measurements vary
with scheduling and driver load. Full-density runs draw all instances.

| Geometry / skinning | Instances | Native Blood | Native completed | Web interval | Web completed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full / CPU | 1 | 0.352 | 71.1 | 80.1 | 171.2 |
| Full / CPU | 10 | 6.776 | 163.3 | 135.9 | 467.6 |
| Full / CPU | 50 | 20.307 | 732.7 | 627.0 | 1653.0 |
| Full / GPU | 1 | 0.037 | 141.4 | 85.1 | 244.1 |
| Full / GPU | 10 | 0.138 | 221.2 | 164.3 | 522.3 |
| Full / GPU | 50 | 0.400 | 885.6 | 661.3 | 2213.5 |
| Reduced / GPU | 1 | 0.008 | 54.9 | 63.1 | 129.3 |
| Reduced / GPU | 10 | 0.013 | 77.7 | 64.0 | 179.0 |
| Reduced / GPU | 50 | 0.057 | 96.3 | 99.5 | 248.8 |

On SwiftShader the compute route reduced Blood frame time, while native
completion and browser frame interval both increased in this run. Even
the reduced geometry exceeded the 16.7 ms budget for 60 Hz. No physical
GPU was available for comparison.

At 50 full-density shells, each pass draws 1,024,000 triangles. The
per-frame character upload falls from 8,224,000 bytes to 40,800 bytes
(50 × 17 × 48). Both paths also write a 112-byte view and 64 bytes of
ground vertices. The CPU reference skins positions in 256-vertex chunks.
The compute route dispatches once per batch and shares its output between
the light and camera. Both issue one indexed instanced draw per pass plus
the floor draw. The material uses face derivatives, so this comparison
excludes skinned tangents and normals from the standalone skin profile.

See [full percentiles](evidence/shell.json) and the [source ledger](reuse.json).
The earlier [robot results](evidence/timings.json) were CPU-only with a
different shadow size and mesh. They are not the baseline in this table.

## Interfaces

`target/rig-view/rig.h` declares the native ABI. The freestanding module
uses the same records with pointer and element-count pairs. Supply disjoint
caller-owned storage. A zero result rejects the call and invalidates all
outputs. The robot uses mesh node 11 and a two-second loop.
The shell uses node 0 and a four-second loop. Both use clip 0.
The loader supports up to 10,280 vertices, 64 joints and 128 nodes.

* `rig_load` writes vertex, caster-index and joint counts. Each 48-byte Bind
  stores XYZ, four u32 joints, four f32 weights and RGB. Each 48-byte Pose
  stores the X, Y, Z and origin columns of Bloodshot Transform3D without
  homogeneous padding, in frame-major then skin.joints order.
* `rig_batch` writes the same 112-byte LitView on both paths. Its last four
  words are the vertex stride per instance, visible count, shadow flag and
  joints per instance (zero for the CPU route). In compute mode it writes
  three 16-byte f32 rows per joint, including placement, and four receiver
  vertices. Use the compacted count to determine transfer lengths.
  Keep the 48-byte bind rows and u32 index stream resident on the device.
  `LitPass.open` and `litTarget` accept explicit capacity and shadow dimensions.
  The compute output buffer is shared across passes and owned by the target.
* The compatible CPU export `rig_frame` takes the caller's tick, count, viewport and camera input.
  Output is a 112-byte LitView plus 16-byte LitVertex records. Position is
  three f32 values. Albedo is one 0x00RRGGBB word. Four receiver vertices
  follow all instance blocks. Six extra indices address that receiver relative
  to the end of the first instance. Only the camera pass draws it.
* The GPU passes have no dependency on the world, animation or asset loader.
  They borrow the device and copy uploads. The browser target submits directly.
  Native `LitPass.encode` records into the caller's encoder. Submit before
  overwriting the slot. Close each owning pass once.
  The native capture helper blocks for readback.

## Reproduce from an installed source kit

The default checkout build verifies the extraction against the original
Bloodshot tree. A selective installation contains the extracted sources.
Set `RIG_SDK` to the installed directory for both build and native runs.
This selects the same sources for Blood, the browser shader and loader,
the native renderer and notices. The build checks SHA256SUMS
with `shasum`. Use the archive audit below to verify the selected files
against the source kit.

```sh
stage=$(mktemp -d)
kit="$stage/bloodsport.tar.gz"
export RIG_SDK="$stage/sdk"
python3 scripts/sdk.py "$kit" --with-hosts
python3 scripts/sdk.py "$kit" --install "$RIG_SDK" \
  --package animation --package assets --package gfx --gfx-adapter lit --gfx-adapter native
python3 scripts/sdk.py "$kit" --audit "$RIG_SDK" \
  --package animation --package assets --package gfx --gfx-adapter lit --gfx-adapter native
examples/rig-view/build.sh
examples/rig-view/native.sh
python3 examples/rig-view/check_web.py --compare
```

Use the same WGPU_HOME and browser prerequisites as the checkout build.
The robot requires the lit and native adapters: the WGSL shader and the
Blood renderer. The window also uses the C headers of the lit adapter. It does not need the command gallery or its shader
bundle. Add `--package platform_native` to installation and audit if using
a native window. Unset `RIG_SDK` to return to the checkout build.

[check_kit.sh](check_kit.sh) runs both routes in an isolated Linux project
with only the examples and the installed SDK, auditing before and after.
The original robot passed 159 Blood tests and six native/browser view
comparisons each with GPU skinning at 1,024-pixel shadows and CPU skinning
at 512. Maximum channel differences were at most one on SwiftShader.
CPU skinning is an explicit choice for the basic robot. It still requires
a graphics device. Select `?skin=cpu&shadow=512` in the browser or
`RIG_CPU=1 RIG_LOW=1 examples/rig-view/native.sh` on Linux. Morph and
studio variants require the compute path.

For physical GPU measurement on Linux, build as above and use the
hardware driver without a software ICD override.

```sh
unset VK_ICD_FILENAMES VK_DRIVER_FILES BS_ALLOW_NONCOMPLIANT
examples/rig-view/native.sh --timer >target/rig-view/timer.log
python3 examples/rig-view/report.py target/rig-view/timer.log
```

On Apple Silicon use the macOS Blood toolchain and the
`scripts/bgpu.sh` prefix with `WGPU_HOME="$PWD/.tools/bgpu-v0.1.4" examples/rig-view/native.sh --timer`.
Run `build.sh` before it. The headless program omits SDL. Check adapter name and type before
reporting results. The timer distinguishes queue completion from optional
GPU ticks. Keep missing timestamps marked unavailable. Physical Linux
and Apple GPU measurements remain pending.

For context, a concurrent Linux checkout run on SwiftShader with GPU
skinning reported the following p95 milliseconds over 20 samples after
five warmups. Completion is wall time. Passes use timestamp queries and
their percentiles do not add up to the completion percentile. The camera
pass dominated at every count on this shared CPU.

| Robots | Completion | Skin | Shadow | Camera |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 50.05 | 0.56 | 4.11 | 48.53 |
| 10 | 71.65 | 1.20 | 3.48 | 69.66 |
| 50 | 203.17 | 5.40 | 21.86 | 177.08 |

## Software timestamp check

The lit-only host installation at `33ec5fd` exposed timestamp queries on
both tested Linux CPU adapters. Both reported 1 ns per tick. That value
converts counters to elapsed time and does not establish timer precision.
The [SwiftShader log](evidence/timer-swiftshader.txt) and
[llvmpipe log](evidence/timer-llvmpipe.txt) come from the same installed
build and the `--timer` command above. Regenerate each summary with
`python3 examples/rig-view/report.py examples/rig-view/evidence/timer-llvmpipe.txt`
or substitute the other log.

| CPU adapter | Robots | Completion | Skin | Shadow | Camera |
| --- | ---: | ---: | ---: | ---: | ---: |
| SwiftShader | 1 | 192.51 | 2.42 | 10.18 | 91.48 |
| SwiftShader | 10 | 133.35 | 2.40 | 5.94 | 95.15 |
| SwiftShader | 50 | 160.99 | 7.81 | 18.92 | 145.43 |
| llvmpipe | 1 | 145.08 | 2.32 | 22.35 | 30.17 |
| llvmpipe | 10 | 53.03 | 1.81 | 13.22 | 31.49 |
| llvmpipe | 50 | 134.01 | 3.23 | 19.82 | 56.27 |

Units are p95 milliseconds over 20 frames after five warmups, at 960×540
with a 1024² shadow map. Completion includes Blood preparation, recording,
submission and queue drain. The last three columns use independent pass
timestamps. Timing excludes mapped reads and presentation. The shared CPU
had large scheduling variations, including slower single-robot completion
than ten-robot completion. These runs verify query support and reporting.
Use the [hardware profile](CROWD.md) for a device-specific measurement.
