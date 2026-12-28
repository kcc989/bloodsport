# Pond · Visible-object outlines

![A selected red and white koi](evidence/pond-640-0.png)

[Overlap](evidence/pond-640-5.png) · [Without ink](evidence/pond-640-6.png) · [Navy](evidence/pond-640-4.png) · [Half resolution](evidence/pond-320-0.png)

Build and serve with the [field instructions](README.md). Open
http://127.0.0.1:8765/pond.html and click a fish or lily pad. Click
the water to clear selection. Overlap moves the red and white koi behind
the gold fish. Click where they cross to select the visible fish. The
320 px link opens the smaller canvas. Add `?measure` or `?small&measure`
for queue timings. Run `examples/draw/field/native.sh --pond` after
building for both native offscreen sizes.

## Caller contract

[Beacon](INK.md) remains the depth-only path. The optional
[selection filter](../../../packages/gfx/selection.wgsl) needs an
application-provided object map. It allocates no scene data.

1. Assign IDs in 1 through 16,777,215. Reserve zero for background and
   no selection. Store the low, middle and high bytes in RGB respectively
   as byte / 255 in a linear RGBA8 render target. Use unblended,
   single-sample writes with no color conversion. Alpha is ignored.
   Match the visibility, discard, camera and sample positions of the
   color and depth buffers. Pond writes both colors and depth in one
   instanced draw using [dual targets](pond.wgsl).
2. Supply equally sized stored linear color, sampled depth and ID targets
   through [selection_group](../../../packages/gfx/outline.blood).
   Use `OutlineInputs` for color, depth, uniform and pipeline. The separate
   ID argument is mandatory. Linear color may be RGBA8 or RGBA16Float.
   Pond uses two RGBA8 outputs. [Helios](HELIOS.md) sets both `dual` and
   `hdr` for an RGBA16Float first output and a linear RGBA8 ID output.
3. Use an offscreen HDR pipeline with `selection.wgsl`. Allocate a
   48-byte uniform. Upload `selection_style` before starting passes.
   It packs the existing `OutlineStyle` followed by the selected ID
   and padding. Invalid IDs or styles leave the upload data untouched.
4. Begin a pass on a separate RGBA16Float attachment, issue
   `selection_draw(group,width,height)` and store the result. The
   validator checks all three input extents and the output. Style edits
   need only this pass and the final display draw. Refresh all scene
   targets and invalidate cached picks after a visibility change.
5. Drop groups before the bound resources. Replace all size-dependent
   attachments together on resize. The native example releases its
   command context before resizing. Browser resolution links use fresh
   contexts. Rebuild on device replacement.

The shader checks eight directions from each visible selected texel.
Each ray stops at its first different ID. A line appears inside the
selection only when the neighbor is farther by more than the threshold.
Feather ramps coverage in device-depth units. The reversed flag swaps
the sign for reversed depth. Radius is 1–4 target pixels, with diagonal
reach rounded to the nearest radius divided by √2. Edges that leave the
viewport are ignored. Equal-depth neighbors, coplanar decals and
transparent layers without matching depth and ID writes are outside the
intended use. Thin features may be entirely covered by the chosen ink.

## Comparison and cost

The pinned MIT Bloodshot [viewer](../../../vendor/bloodshot/src/host/viewer/viewer_selection.blood)
retains the unmarked image for selection changes. Its Mac
[viewer_outline_paint](../../../vendor/bloodshot/src/mac/pathtrace_exec_mac.m)
checks transitions to the four direct neighbors on both sides of the
boundary. The Linux entry is a stub. See [source hashes](../reuse.json)
for revision `9cd73ba4589f3d5d78c5d4eebfe2b875b3bdcc96`.
Pond keeps that redraw policy and adds a depth gate and inward coverage.
The artwork is original. Presentation uses the existing Bloodshot sRGB
transfer function.

For the overlapping scene, applying the four-neighbor transition rule
to the captured 640 × 384 IDs marked 2,125 pixels, including 1,070
outside the selected fish and 337 on the foreground gold fish. This
compares mask rules on identical inputs. No Mac code was run.
The three-pixel filter marked 2,280 selected pixels and zero outside.
[The reference test](pond_test.py) derives the depth order from the
application's fixed per-ID layers. It computes the expected mask from the
stored ID map and checks the actual changed pixels against it, then
checks linear composition and display encoding from the pre-filter
color capture.

All sixteen visible Chromium RGB images matched native wgpu and the
CPU reference exactly under Linux SwiftShader. Both masks matched the
predicted pixel sets at each tested style. The browser test also clicked
the nearer fish in the overlap and verified the picked ID.

| Canvas | ID bytes | HDR output bytes | Three-pixel overlap coverage | Native ms | Chromium ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| 320 × 192 | 245,760 | 491,520 | 1,104 | 7.71 | 11.50 |
| 640 × 384 | 983,040 | 1,966,080 | 2,280 | 22.12 | 31.25 |

Sizes are logical texel bytes, excluding the original color, depth and
driver padding. Browser picking reads the ID map once per picked pose
through an equally sized staging buffer, then caches a CPU copy. The
outline pass itself needs no readback. Check support for three sampled
textures, one uniform and four bindings. The example uses two color
attachments with a 16-byte per-sample limit check. Both hosts release
all 12 handles. The Chromium test observes destruction of four textures,
two uniforms and two staging buffers across the two picks requiring
new data per resolution.

Timings are median wall milliseconds through queue completion for ten
serialized submissions after one warmup on a shared software renderer.
The original pose was cached. Each submission uploads the three-pixel
style, filters the selection and encodes for display. Chromium includes
WASM planning, view acquisition and updating the status. Native uses a
prepared command list. These measurements exclude picking, scene
rendering and readback. No physical GPU was measured.
