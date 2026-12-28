# Survey crew

A two-second GLB animation with 11 joints, 10 rotation tracks, inverse binds,
a blended waist and a shared index buffer. The application samples 120 poses
at load through `assets.load_skin` and `animation.sample_skin`. Every frame
it calls `animation.skin_positions` for each robot and writes a contiguous
block of world-space vertices. Instances use different clip phases. Both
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
[wgpu-native prefix used by draw](../draw/README.md). An offscreen run
produces 12 frames under `target/rig-view` in tightly packed 960×540 RGBA8.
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

With the same `WGPU_HOME`, SDL2 development headers and an X11-capable Vulkan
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
25.0.7, SDL 2.32.4 and Xvfb 21.1.16. Wayland and physical GPU displays
remain unverified.

## Measurement

```sh
examples/rig-view/native.sh --bench > target/rig-view/native.log
python3 examples/rig-view/check_web.py --bench
python3 examples/rig-view/timings.py
```

Each row includes 100 samples after warmup at 960×540. Native timings
include skinning, packing, uploads, both passes and waiting for completion,
without readback. Browser timings measure the frame callback interval and
the time from callback entry through queue completion, including backlog and
JS dispatch. GPU timestamp queries and physical hardware were unavailable.

| Robots | Native Blood p95 ms | Native completed p95 ms | Browser interval p95 ms | Browser completion p95 ms |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 0.040 | 36.4 | 43.1 | 94.6 |
| 10 | 0.069 | 57.8 | 60.6 | 156.3 |
| 50 | 0.194 | 62.4 | 77.5 | 200.5 |

These software runs missed the 60 Hz budget. See the [percentiles](evidence/timings.json)
and [source ledger](reuse.json). This fixture is much smaller than the
[10,280-vertex skin study](../skin/README.md).

## Interfaces

`target/rig-view/rig.h` declares the native ABI. The freestanding module
uses the same records with pointer and element-count pairs. Supply disjoint
caller-owned storage. A zero result rejects the call and invalidates all
outputs. The fixture expects mesh node 11, clip 0 and a two-second loop.
The loader supports at most 2,048 vertices, 64 joints and 128 nodes.

* `rig_load` writes vertex, caster-index and joint counts. Each 48-byte Bind
  stores XYZ, four u32 joints, four f32 weights and RGB. Each 48-byte Pose
  stores the X, Y, Z and origin columns of Bloodshot Transform3D without
  homogeneous padding, in frame-major then skin.joints order.
* `rig_frame` takes the caller's tick, count, viewport and camera input.
  Output is a 112-byte LitView plus 16-byte LitVertex records. Position is
  three f32 values. Albedo is one 0x00RRGGBB word. Four receiver vertices
  follow all instance blocks. Six extra indices address that receiver relative
  to the end of the first instance. Only the camera pass draws it.
* The GPU passes know only the index ranges, vertex records, view and light.
  They borrow the device and copy uploads. The browser target submits directly.
  Native `lit_encode` records into the caller's encoder. Submit before
  overwriting the slot. Close each owning pass in place. Close is idempotent.
  The native capture helper blocks for readback and exits on failure.
