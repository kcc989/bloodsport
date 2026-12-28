# Morph before skinning

See [surface frames](FRAMES.md) for normal and tangent morphing, nonuniform scale and reflected handedness.

![Chromium at the broad shape key](evidence/morph-wide.png)

[Second shape key](evidence/morph-tall.png) · [50 instances in SDL](evidence/morph-window.png)

This optional example adds two original position targets and a signed
weight track to the [CC0 KayKit running character](CHARACTER.md).
The pinned source supplies the mesh, atlas, 41 joints and Running_A clip.
The [converter](knight.py) derives the offsets from bind-space positions.
It keeps the GLB under target/. No asset download runs in CI.

## Run

Use the Linux prerequisites from [Character](CHARACTER.md), including
NumPy, Pillow, Playwright and Chromium. Mesh reduction is unnecessary.
From a committed checkout run `examples/rig-view/morph.sh`. It packs the
current HEAD with hosts, selects gfx, assets and animation into a new
directory, audits the install, then builds and runs native and WASM clients
using the installed headers, JS and WGSL. Results go under
`target/rig-view/morph-gpu-512`.

For interactive use in the source tree run

```sh
examples/rig-view/build.sh
python3 examples/rig-view/knight.py --morph
RIG_MORPH=1 RIG_LOW=1 examples/rig-view/native.sh --window
python3 -m http.server 8765 --bind 127.0.0.1 --directory target/rig-view/web
```

Open [the WebGPU sample](http://127.0.0.1:8765/?mesh=morph&shadow=512).
Click the canvas to pause and move horizontally to scrub. Press V while
paused in Chromium to download the visible LitVertex records. Each is
three little-endian float32 coordinates and one packed uint32 material word.

## Renderer contract

The [Blood application](morph.blood) pairs the skin and morph tracks with
`assets.load_morph_skin`. It samples the 0.8 second loop at 120 phases
and plays at 60 phases per second. Each visible instance copies its
palette and weight row together during culling. Callers can supply any
finite signed coefficients and control time independently of the renderer.

1. Use [gfx.morph_layout](../../packages/gfx/lit.blood) to budget the five
   storage bindings for the requested capacity. The position path accepts
   1–256 targets, at most 4,194,304 vertex-target pairs, 1–64 joints and
   up to 65,535 groups of 64 vertices. Check for at least five storage
   bindings per compute stage and binding indices through 9.
2. Supply target-major XYZ offsets as tightly packed float32s in mesh
   units. Pass `morph` to [litTarget](../../backends/gfx-web/lit.js), or
   pass them as `LitMesh.offsets` to
   [LitPass.open](../../backends/gfx-native/lit.blood). Open a new pass or change
   the browser cache revision when offsets change. The ordinary skin entry point uses no morph buffers.
3. Supply weights in visible instance order, all targets per instance.
   Pass a Float32Array after the transforms to submit, or use
   the `weights` of `LitPass.upload`. Record `LitPass.deform`
   before `LitPass.cast` and `LitPass.shade`. The [shader](../../backends/gfx-web/lit.wgsl)
   accumulates local offsets before applying the four joint influences.
   This path derives face normals after skinning. It rejects the smooth
   option and does not evaluate normal or tangent targets.
4. For inspection only, await `readVertices(byteLimit)` in the browser
   or use `Capture.read_buffer` on the native vertex buffer. The browser queues
   the copy before returning control, permits one pending read per target
   and excludes receiver vertices. Normal playback needs no readback.

## Evidence and limits

For 3,716 vertices and two targets, immutable offsets take 89,184 bytes.
The atlas, indices, bind rows and offsets total 4,511,656 upload bytes.
Each visible instance needs 1,968 palette bytes and eight weight bytes
per frame. Constants and ground add 176 bytes. Total frame uploads
are 2,152 / 19,936 / 98,976 bytes for 1 / 10 / 50 visible instances.
The 50-instance output needs 2,972,800 bytes plus 64 for the ground.
These counts exclude backend padding, render targets and driver allocations.

The native CPU oracle runs animation.morph_vectors then skin_positions.
Both wgpu-native and Chromium SwiftShader readbacks of every position at
phases 0, 30 and 90 differed by at most 5.97e-8 in world coordinates.
Six native and browser scene crops agreed within one RGB level including
shadow toggling and crowds. The SDL llvmpipe run exercised motion, pause,
scrubbing, shadows, camera culling, resizing and close on Xvfb.
All measurements use software Vulkan.

For a synchronized native measurement run
`RIG_LOW=1 RIG_MORPH=1 examples/rig-view/native.sh --bench`.
After 10 warmup frames, nearest-rank p95 wall time through queue completion
for 40 frames was 88.07 / 99.11 / 431.32 ms at 1 / 10 / 50 instances on
this shared SwiftShader guest. These measurements include CPU work and a
blocking device poll. [Stage breakdown and software versions](reuse.json).
