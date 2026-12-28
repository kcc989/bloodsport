# Beacon · Depth outlines

![Navy contours on a lighthouse island](evidence/ink-0.png)

[Off](evidence/ink-1.png) · [Wide strokes](evidence/ink-3.png) · [Gold after rotating](evidence/ink-5.png) · [Outer strokes](evidence/ink-7.png)

Build and serve with the [field instructions](README.md). Visit
http://127.0.0.1:8765/ink.html to rotate the camera, vary the sampling
radius or switch ink. The scene uses one instanced draw for 70 boxes.
Dragging View renders fresh color and depth. Changing ink or radius
reuses both stored textures. Reset restores the original camera and style.
Use `examples/draw/field/native.sh --ink` after building to run just
the native capture. Add `?measure` to the browser URL to time the passes.

## Applying lines to another scene

1. Render opaque scene-linear color and depth to equal-sized single-sample
   targets. Store both attachments. Use `gfx.hdr_texture` for the color.
   Allocate a second HDR texture of the same dimensions for output.
2. Create an offscreen HDR pass pipeline with
   [outline.wgsl](../../../packages/gfx/outline.wgsl). Create a 32-byte
   uniform and use [outline_group](../../../packages/gfx/outline.blood)
   to bind source color, sampled depth and uniform at bindings 0–2.
3. Use `outline_style` to pack the caller's linear RGB ink, opacity,
   radius, threshold, feather and depth direction. Supply a byte offset
   aligned to four. The command has code zero on invalid input and leaves
   the payload unchanged. Submit uploads before opening render passes.
4. Begin a pass on the separate HDR target and append
   `outline_draw(group,width,height)`. End and store the pass before
   sampling the result. The validator checks equal input and output
   sizes, rejects discarded inputs and prevents feedback. Apply the
   display transfer once at presentation or continue with [bloom](GLOW.md).
5. Dispose groups before their dependencies. Replace targets and groups
   together after resize, with fresh generations. Rebuild the context
   after device loss. The example uses reload for device replacement.

The filter allocates no resources. Budget one additional RGBA16Float
attachment (1,966,080 logical bytes at 640 × 384), a 32-byte uniform,
one pipeline and one group. Check for two sampled textures and one uniform
in the fragment stage, three bindings in group zero, eight color attachment
bytes per sample and support for the requested dimensions. The browser
example also binds a 4 KiB vertex-stage storage buffer for the scene.

## Edge behavior

At each pixel the shader measures the positive second difference
`(depthA - center) + (depthB - center)` of opposing samples. It takes
the largest response across horizontal, vertical and diagonal pairs
inside a radius of 1 through 4 pixels. Incomplete pairs at the viewport
boundary are skipped. This cancels a planar slope and inks the near side
of a depth step. Equal-depth changes of paint alone produce no line.
The default assumes smaller depth means closer. The reversed flag swaps
the sign for reversed depth inputs. Beacon uses that flag on ordinary
depth in Outer mode to draw the far side instead.

Threshold and feather are in device-depth units. Feather zero selects a
strict hard cutoff. Otherwise a smooth transition covers threshold through
threshold plus feather. Style alpha scales that coverage. The output
preserves source alpha. Composite transparency separately if its surfaces
do not write depth. See [Pond](POND.md) for the opt-in object ID variant. The depth-only
filter has no object IDs, surface normals or
temporal history. It can mark sharp creases and miss small depth gaps at
a distance under perspective projection. Adjust threshold for the camera.
The radius is a sampling limit, with no guarantee of constant line width.

## Reference and checks

Bloodshot's Linux outline helper tessellates glyphs. Its drop-shadow
style uses a source silhouette. This depth filter is original. Beacon
reuses the existing [Bloodshot sRGB transfer](../../../packages/gfx/shadow.wgsl)
from MIT revision `9cd73ba4589f3d5d78c5d4eebfe2b875b3bdcc96`.
See the [reuse record](../reuse.json) for upstream paths and hashes.

The native harness uses a separate 3,932,160-byte buffer to capture
pre-filter linear RGB and depth via [an inspection shader](inspect_depth.wgsl).
The browser skips this allocation. [NumPy tests](ink_test.py) check affine
ramps and depth steps for every radius, then reconstruct each image from
those captured inputs and compare with the native image and visible
Chromium canvas. This checks the filter and presentation, with the scene
rasterizer providing the inputs. Tests also check reset and destruction
of all three browser textures and three buffers. Native and browser
release all 15 and 12 handles respectively.

All eight RGB images matched exactly on Linux SwiftShader across the
reference, native wgpu and visible Chromium canvas. Coverage counts
pixels where any 8-bit channel changed by more than eight compared with
Off at 32 degrees.

| Style | Changed pixels | Native median ms | Chromium median ms |
| --- | ---: | ---: | ---: |
| Off | 0 | 9.52 | 35.25 |
| Navy 1 px | 3,358 | 27.45 | 61.00 |
| Navy 2 px | 4,801 | 21.58 | 79.65 |
| Navy 4 px | 13,970 | 34.72 | 92.55 |

Ten serialized submissions after one warmup measured wall time through
queue completion. They reused the scene and timed style upload, filtering
and display encoding. Off still copies color and encodes the result.
Browser timings include WASM planning, view acquisition and status text.
Native timings use a prepared plan. The shared CPU was noisy, including
a faster native median at radius two than one. These are software timings
and exclude readback. No physical GPU was measured.
