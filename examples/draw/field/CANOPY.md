# Canopy

![Wide filtered shadows on the tiled receiver](evidence/canopy-wide.png)

Run the [field commands](README.md) and open
http://127.0.0.1:8765/canopy.html. Use **Filter** for
[nearest comparison](evidence/canopy-hard.png),
[linear comparison](evidence/canopy-linear.png) or nine linear taps.
Move **Sun** to shift the projected shadow horizontally. **Batch** switches
between one indexed draw with 15 instances and 15 indexed draws. **Save**
downloads the display-encoded 512×320 RGBA8 bytes. The optional query
`?depth=1` chooses Depth24Plus and `?depth=2` selects Depth32Float.
The default is Depth16Unorm.

For live Linux presentation use `examples/draw/field/native.sh --canopy`
with the [SDL prerequisites and Xvfb test](GRAPH.md). Press **F** for
filter, **B** for batching, left or right to move the sun and Escape to
exit. The SDL surface is fixed at 512×320.

## Recording the two passes

The [application](canopy.blood) writes an indexed caster into a separate
payload before setup. Replace the 17 float2 positions and 48 indices or
change the buffer lengths, uploads and draw count for another mesh.
The [vertex shader](caster.wgsl) projects the caster onto a 128×80 map.
It combines a dynamic uniform base with the built-in instance number.
The receiver is a separate fullscreen triangle.

1. Allocate a [depth_target](../../../packages/gfx/shadow.blood) with the
   chosen format. Use the same `depth_format` on a `pass_pipeline` with
   `depth`, `offscreen` and `depth_only` enabled. The shader needs a
   vertex entry point only. Record `begin_depth`, draw, and `end_pass`.
   The pass has no color attachment, fragment stage or presentation
   dependency. The standard depth test uses less with writes enabled.
2. For shading, pair a `comparison_sampler` with the stored map.
   `shadow_material` creates group zero for depth, comparison sampler,
   sampled 2D color and a uniform. Use `typed_group` for a custom layout.
   [Reusable WGSL](../../../packages/gfx/shadow.wgsl) expects light NDC
   after division by W. Y points upward and Z spans zero to one. A
   positive bias subtracts from the receiver depth for LessEqual.
   Outside the light volume the helper returns full visibility.
   Choose clamp addressing to avoid wrapping taps across map edges.
3. The [receiver](terrace.wgsl) reads sRGB albedo through the GPU's
   decoding view. Shadow attenuation and the ambient contribution operate
   on linear RGB. The final shader converts RGB once using Bloodshot's
   piecewise transfer function adapted from
   [shader_registry.blood](../../../vendor/bloodshot/src/shading/stamps/shader_registry.blood).
   Alpha stays linear. The example copies the encoded result unchanged to
   a non-sRGB surface. For an sRGB render target, return linear color and
   let the attachment encode it. Keep intermediate blending in linear light.

Rebuild the map whenever caster positions or their light projection change.
Here the Sun slider translates only the planar receiver lookup. Phase 3
reuses the stored depth and updates a 16-byte uniform. Changing the batch
mode explicitly rebuilds the map. Reuse after discard or before the first
store fails preflight. The SDK does not track scene dirtiness.

## Limits and verification

This example requires two sampled textures, one sampler and one uniform
per relevant shader stage, four bindings in a group, a dynamic uniform
binding with alignment compatible with 256-byte offsets, at least 3840
buffer bytes and a 512-texel dimension. The single-sample map supports
Float32, Unorm16 and Plus24. Plus24 precision is device-dependent. Stencil
and multisample depth remain separate. Driver validation covers the final
WGSL interface.

The [browser check](canopy_test.py) compares screenshots and downloads
with [native readback](native/canopy.blood), checks light and shadow RGB against
independent transfer calculations, counts draws and verifies disposal.
The native check also replaces the mesh, verifies rejection of an
ordinary sampler, and compares stored-map reuse with fresh draws.
See the [reuse record](../reuse.json) for timings. These tests cover
software Vulkan. They do not establish hardware speed or macOS behavior.
