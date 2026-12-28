# Silk

![Streaks over a rotating decal and filtered shadows](evidence/silk-0.png)

Build with the [field instructions](README.md). Open
http://127.0.0.1:8765/silk.html or run
`examples/draw/field/native.sh --silk` with SDL2 and Vulkan.
Click to move the emitter and point light. Scrub the browser slider or
step 20 ms with the native arrow keys. Use Play or native Space for playback.
The E, T, D and S keys toggle the emitter, trails, decal and shadows.
Escape closes the native window.

[Blood](silk.blood) takes a time in milliseconds and a source position.
It owns the geometry, seed, lamp and pass order. Moving the source resamples
the entire stream at the new origin. The Trails switch draws straight
velocity streaks with 85 ms exposure. It stores no position history.

## Use in another application

* Give [ParticleSystem](../../../packages/gfx/particles.blood) an absolute
  nanosecond time and a caller-owned ParticleInst slice via `eval_into`.
  Handle ParticleCapacity or use `window` and `eval_range` in birth order.
  The [generator](../../../packages/gfx/extract_particles.py) extracts
  Bloodshot's stateless sampler, including gravity and drag. External force
  fields are omitted. See [source hashes, license and timings](../reuse.json).
* Call [pack_particles](../../../packages/gfx/effects.blood) with pixel
  dimensions, exposure seconds, the live prefix and an upload budget in
  bytes. Upload the first 16 bytes as a uniform and 64 bytes per instance
  as storage. Split streams above 128 records into separate batches.
* Compile [particles.wgsl](../../../packages/gfx/particles.wgsl) for both
  compute and render. Bind the view, input, visible output and 16-byte
  indirect arguments at group 0 bindings 0 through 3. Dispatch exactly one
  workgroup per batch. The prefix sum rejects offscreen bounds and preserves
  input order. Supply a full 8192-byte output to avoid truncation.
  For rendering bind the view and visible output at 0 and 1. Use
  `draw_indirect` with the arguments buffer. The application controls
  transparency order. There is no depth sort.
* Use `PassPipeline {premultiplied:true, ...}` for premultiplied source-over.
  The ordinary alpha flag expects straight RGB. Silk blends into a linear
  RGBA8 target and encodes sRGB once on presentation.
* Use `pack_decal` for a 32-byte rotated rectangle and include
  [decal.wgsl](../../../packages/gfx/decal.wgsl) in the receiver shader.
  The function takes a planar receiver coordinate and a straight-alpha
  texture. Silk uses nearest texels from a 16×16 sRGB image, a comparison
  shadow map for directional light and an unshadowed point light.

The [local host kit](../../../docs/SDK.md#build-two-clients-from-one-archive)
includes all three WGSL files under `packages/gfx` when you select `gfx`.
The portable kit contains only the Blood portion of the effect. Run
`scripts/conformance/field.sh` from the checkout for a graphics-only
install, native and browser comparison and post-build audit.

## Budgets and verification

The command stream allows 63 nonzero resource slots and 4096 commands
including finish. Silk allocates 32 command slots and retains 22 handles
across frames. The eight buffers total 16,808 bytes. The three textures
are 128×80 depth32float, 512×320 RGBA8 and 16×16 sRGB. There is one
comparison sampler, five pipelines and five bind groups. Sizes exclude
driver padding and the presentation surface. Each frame uploads 64 bytes
plus 64 per sampled particle, at most 8,256 bytes. Drawing requires zero
readback. Records downloads the four indirect words plus visible records.

Each host checks for 128 invocations along X, 512 bytes of workgroup
storage, three storage buffers, 8192 bytes per storage binding, four
bindings per group, a uniform, two sampled textures, a sampler and a
512-pixel texture dimension. Use browser `submitChecked` at setup for
WGSL diagnostics with command, resource, shader index, line and column.
Native pipeline and shader labels include resource and shader IDs.

[The browser test](silk_test.py) compares eight visible Chromium captures
with native SwiftShader readbacks, compares both compacted streams against
a CPU bounds test and checks teardown. At 1100 ms all 79 streaks survive.
[With trails disabled](evidence/silk-1.png) 77 survive. After
[moving the source and seeking to 1720 ms](evidence/silk-6.png) 74 of
92 survive. Reset restores the first frame byte for byte. These are
software renderer checks. The Node benchmark measures WASM sampling,
packing, planning and validation only.

[The SDL window](evidence/window-silk-0.png) ran on llvmpipe under a
dedicated Xvfb. The initial, T and E states differed from SwiftShader by
at most 13, 14 and 4 channel levels respectively. Mean absolute error
was below 0.032 on the 0–255 scale in each frame. The cross-driver test
requires a maximum of 16 and a mean of at most 0.05. Browser and native
SwiftShader checks require exact equality.
