# Orbit · Scene-linear bloom

![Chromium capture of an eclipse over an inlet with bloom at 45 percent](evidence/orbit-1.png)

[Same scene without bloom](evidence/orbit-2.png) · [Blood commands](orbit.blood) · [Scene shader](orbit.wgsl)

Build and serve using the [field instructions](README.md). Visit
http://127.0.0.1:8765/orbit.html to change bloom and exposure. Calibration
shows a soft-knee patch, an isolated hot pixel and a bright corner. Reset
restores the original eclipse. Append `?measure` for queue completion
samples in `window.timings`. Run `examples/draw/field/native.sh --orbit`
after building for just the native offscreen captures and timings.

## Integrating a different scene

The existing post adapters consume RGBA8. The rig shader applies its
display grade before presentation. Feed the new pass scene-linear radiance
directly, before tone mapping and encoding. Already clipped highlights
cannot be recovered.

1. Create a single-sample `gfx.hdr_texture` and render to it using
   `PassPipeline {offscreen:true,hdr:true,...}`. This is filterable
   RGBA16Float. The portable path excludes MRT, MSAA, raw copy and byte
   readback for this format. Depth and linear blending are available.
2. At the default three levels reserve 17 consecutive slots in a single generation, excluding slot 0
   and the source. Set [Bloom](../../../packages/gfx/bloom.blood) to the
   source handle and its exact dimensions. Supply four consecutive shader
   modules starting at `shader`. Concatenate `packages/gfx/bloom.wgsl`
   with each of `bloom_extract.wgsl`, `bloom_reduce.wgsl`,
   `bloom_expand.wgsl` and `bloom_grade.wgsl` in order. Prepend
   `packages/gfx/shadow.wgsl` to the grade for its shared sRGB function.
   The example builds from the source tree.
3. Append `bloom_setup` with a scratch budget in bytes, then finish.
   Check the returned count before submitting. A zero count signals
   failure. Before drawing, upload the 16-byte `bloom_grade` uniform.
   Threshold and knee are scene-linear, with knee between zero and the
   threshold. Intensity ranges from 0 to 64 and linear exposure from
   0 to 65504. Invalid parameters produce an invalid command.
4. End and store the source pass. Append `bloom_filter` whenever the
   source, threshold or knee changes. It draws five fullscreen triangles,
   retaining half, quarter and eighth resolution reductions and two
   reconstructions. Odd dimensions round upward, with clamped edges.
   The caller can sample `bloom_output` in a custom shader. It contains
   half-resolution linear glow before intensity and exposure.
5. For opaque presentation use `bloom_present` and `finish_at` on a
   same-size non-sRGB UNORM surface. See [Glow](GLOW.md) for optional
   shorter chains and caller-owned HDR output. The grade adds glow, multiplies by
   exposure, applies per-channel Reinhard and encodes sRGB once. Reuse
   the stored textures for edits to intensity or exposure alone. Even a
   zero-gain presentation needs an initialized glow texture. For a
   transparent workflow composite the scene first or supply a custom grade.
6. Dispose any extra groups referencing the output. Append `bloom_release`
   before disposing the source. On resize rebuild with advanced handle
   generations. On device loss discard the context and create fresh
   resources. The browser example requires reload on loss.

Portable dimensions are 1 through 8192 per axis, subject to device limits.
Check for two sampled textures, one sampler, one uniform, four bindings
per group and eight color attachment bytes per sample. At 641 × 361 the
source needs 1,851,208 bytes and `bloom_bytes` reports 1,193,840 bytes of
intermediate texels. Both figures exclude driver padding. Orbit retains
six textures, two buffers, one sampler, five pipelines and seven groups.
All 21 handles are released. The Chromium test verifies six texture and
two buffer destructions against creation counts.

## Origin and measurements

The [MIT Bloodshot source](../../../vendor/bloodshot/src/mac/shaders/bloom.metal.inc)
at `9cd73ba4589f3d5d78c5d4eebfe2b875b3bdcc96` supplies the per-sample
soft knee before averaging, five-tap reduction and isotropic eight-tap
expansion with 0.71 coarse weight. See the [source hashes](../reuse.json).
This WGSL port omits the display-referred boost, separate halation and
anamorphic wings. Orbit's scene is an original procedural shader.

The [test](orbit_test.py) compares six actual Chromium canvas screenshots
with native readback and checks both calibration frames against an
independent NumPy implementation with float16 intermediate rounding.
The calibration frames matched exactly. Scene frames differed by at most
one channel level on the 0–255 scale. Bloom changed 42,051 pixels at
default exposure with a maximum increase of 187. Reset reproduced the
first frame exactly.

Median wall milliseconds for ten serialized submissions after one warmup
on a shared Linux CPU running SwiftShader on both hosts were as follows.

| Work per submission | Native wgpu | Chromium WebGPU |
| --- | ---: | ---: |
| Scene, filter and grade | 100.49 | 193.90 |
| Stored scene, filter and grade | 15.61 | 50.70 |
| Stored glow and scene, grade alone | 4.49 | 13.65 |

Native times start with a prepared command list. Browser times also
include WASM planning, acquiring the canvas view and updating the status
text. Both include validation, submission and waiting for queue completion,
excluding capture. These are software measurements subject to contention.
No physical GPU or display latency was measured.
