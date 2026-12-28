# Span · Spatial anti-aliasing

![Filtered bridge at sunset](evidence/span-0-1.png)

[Untreated](evidence/span-0-0.png) · [4 × 4 reference](evidence/span-0-6.png) · [Line chart](evidence/span-1-1.png)

Build and serve with the [field instructions](README.md). Visit
http://127.0.0.1:8765/span.html and switch View between the original,
filtered and supersampled frames. In Edge filter mode, vary strength,
absolute threshold and thin-line preservation. The Line chart scene
contains three widths of high-contrast stripes and a low-contrast
control. Reset restores the bridge. Use `?measure` for queue timings.
Run `examples/draw/field/native.sh --span` after building for native
captures of both scenes and the cached-frame benchmark.

## Adding the pass

The [Blood example](span.blood) owns the graph. The
[filter](../../../packages/gfx/edge_aa.blood) has no retained resources
or frame history. It takes an opaque, finite, linear-light RGBA16Float
image. An application can insert it after bloom and tone mapping in a
linear target before sRGB encoding, or filter earlier in scene-linear
space with thresholds adjusted for exposure. Choose whether to filter
stylized ink by placing the pass before or after outlines. Keep IDs,
depth and text overlays outside the color filter.

1. Store the source attachment. Supply a second equal-size HDR texture,
   an offscreen HDR pipeline using [edge_aa.wgsl](../../../packages/gfx/edge_aa.wgsl),
   a 16-byte uniform and a group made with `edge_group`.
2. Append `edge_style` with a four-byte aligned payload offset before
   opening passes. A zero command code indicates invalid input. Both
   luminance thresholds must be exceeded. Absolute is in linear units.
   Relative is a fraction of neighborhood peak luminance. The example
   uses 0.03 and 0.125, strength 1 and preservation 0.5.
3. Append `edge_filter` after the source pass. It writes three commands
   for a full-screen triangle, returning zero if the parameters or command
   capacity are invalid. Validation rejects source feedback, discarded
   data and mismatched dimensions. Use the stored result in a later pass.
   For a true bypass skip the commands and bind the source directly.
   Zero strength still runs a copy through the shader.
4. Dispose the group before its dependencies. On resize replace both
   images and dependent groups with fresh handles. Rebuild on device loss.
   The browser example uses reload for device replacement.

Each pixel first checks the center and four adjacent texels. Pixels above
the contrast gate also read four diagonal texels. The shader sums unsigned
luminance differences over three rows and three columns and blends along
the less variable direction. It reduces blending when both neighbors are
brighter or both are darker than the center. The center contributes at
least half the color. Alpha passes through. There are no lookup textures,
external shader sources, samplers, derivatives or motion vectors.

Bloodshot's shape coverage and path-tracing resolve operate on other
inputs. This original filter uses the Rec.709 luminance coefficients from
[Bloodshot luma709_f32](../../../vendor/bloodshot/src/core/luma.blood)
and the existing [sRGB transfer](../../../packages/gfx/shadow.wgsl).
See the [MIT reuse record](../reuse.json) for hashes at revision
`9cd73ba4589f3d5d78c5d4eebfe2b875b3bdcc96`. The portable MSAA path
in [Overprint](PRESS.md) addresses rasterized primitive boundaries.
Span also filters contrast created inside a fragment shader.

## Measurements

The [scene shader](span.wgsl) with [shared geometry](city.wgsl) renders hard boundaries at the pixel center
or averages 16 regular samples per pixel before display encoding. The
[test](span_test.py) decodes the presented RGB images back to linear
light. It also calculates an independent chart reference by integrating
256 samples per pixel in NumPy. Values below are root mean square error
on the 0–1 scale. Stripe widths are measured vertically. Stripe regions
exclude the horizontal control column, three border rows on each side
and the outermost columns.

| Region | Reference | Untreated | Filtered |
| --- | --- | ---: | ---: |
| Bridge | GPU 4 × 4 | 0.04767 | 0.03901 |
| Whole chart | GPU 4 × 4 | 0.06854 | 0.04361 |
| 1 px oblique stripes | CPU 16 × 16 | 0.08398 | 0.04556 |
| 2.5 px oblique stripes | CPU 16 × 16 | 0.08325 | 0.05057 |
| 9 px oblique stripes | CPU 16 × 16 | 0.08285 | 0.05024 |

Untreated and filtered horizontal controls and the low-contrast interior
matched exactly. Raising the absolute threshold to 1 or lowering strength
to zero reproduced both untreated scenes. Thin-line protection trades
contrast for brightness accuracy. On the 1 px oblique region, mean
linear intensity at originally bright sample centers fell from 0.982
to 0.736 without protection, 0.799 at the default and 0.861 at maximum.
Mean intensity across the entire region was 0.04888, 0.05150 and 0.05410
respectively against the CPU reference of 0.04882. Use low preservation
when average brightness matters. Missing subpixel coverage cannot be
recovered and the filter cannot prevent temporal shimmer. Equal-luminance
color edges may be missed.

All 14 visible Chromium RGB frames matched native wgpu readbacks exactly
on Linux SwiftShader. Both hosts released all 11 example handles. The
browser test verified destruction of both textures and both buffers.
The filter needs one sampled texture, one uniform and two bindings per
group. Check the device dimension limit and support for eight color bytes
per sample. The additional 640 × 384 HDR target requires 1,966,080
logical bytes before padding.

| Stored bridge | Native median ms | Chromium median ms |
| --- | ---: | ---: |
| Encode only | 2.71 | 16.15 |
| Edge filter and encode | 20.35 | 39.10 |

Each median covers ten serialized submissions after one warmup, measured
through queue completion on a shared CPU. Native uses a prepared plan.
Browser timings include WASM planning, acquiring the canvas view and UI
updates. Both omit scene generation, supersampling and readback. These
software wall times give no physical GPU performance estimate.
