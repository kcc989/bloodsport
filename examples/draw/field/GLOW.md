# Glow · HDR particle composition

![Three-level bloom on Silk's shadowed textile](evidence/glow-3-0.png)

[One level](evidence/glow-1-0.png) · [Two levels](evidence/glow-2-0.png) · [No glow](evidence/glow-3-2.png)

Build with the [field instructions](README.md). Open
http://127.0.0.1:8765/glow.html and select a level count. Scrub the
clock to move the trails and rotate the decal. Exposure is a linear
percentage. Bloom scales the filtered radiance. Reset returns to 1100 ms.
Run `examples/draw/field/native.sh --glow` after building for the native
comparison. The browser benchmark uses `?levels=3&measure` or another
level from 1 through 3.

## Using a separate linear output

[Glow's Blood plan](glow.blood) reuses [Silk's scene](silk.blood) with
an sRGB cutout, comparison shadows, a point lamp and a GPU-compacted
stream of premultiplied emissive trails. It changes the emitter gradient
and blends the trails into an opaque RGBA16Float scene. The scene belongs
to the example. [The filter](../../../packages/gfx/bloom.blood) takes
only handles, extents, shader indices, an upload and a scratch budget.

1. Allocate two distinct `hdr_texture` attachments of equal dimensions.
   Set `Bloom.source` and `Bloom.linear_target` to their handles. Set
   `levels` once for the lifetime of the filter. Reserve
   `bloom_handles(d)` consecutive free slots in one generation. Keep both
   attachments outside that range. Use `bloom_scratch(d)` to budget the
   intermediate texels. The legacy `bloom_bytes(w,h)` uses three levels.
2. Follow [Orbit's setup](ORBIT.md) with the same first three modules.
   In slot four concatenate `packages/gfx/bloom.wgsl` and
   `packages/gfx/bloom_linear.wgsl`. All levels share this module layout.
   Check each returned command count. Zero signals failure.
3. Upload `bloom_grade` before opening passes. After storing the scene,
   append `bloom_filter` and `bloom_compose`. The latter writes
   `min(65504, exposure * (scene + intensity * glow))` with alpha one.
   It requires an opaque composite as input. The full-resolution result
   is still scene-linear, with no tone mapping or transfer encoding.
   Repeat only composition and presentation for gain or exposure changes.
   Changes to source, threshold or knee require filtering again.
4. Bind the result with `.HDR2D` for a subsequent shader. This binding
   rejects byte textures. `render_matched` checks texture zero and the
   destination against a declared extent at draw time. The built-in
   composite uses it to catch stale dimensions after resize.
   [This application's final shader](glow.wgsl) divides RGB by one plus
   luminance and uses Bloodshot's sRGB conversion once. A different
   application can keep the result linear through additional passes.
5. Release with the original descriptor. `bloom_release` leaves both
   application attachments alive. Dispose external groups before releasing
   their dependencies. Recreate after a size or level change using fresh
   handles. The browser links create new contexts per level.

## Limits and evidence

The [original filter port and upstream license](ORBIT.md) apply here.
The new linear composition and [measurement shader](meter.wgsl) are
original. Silk supplies the [Bloodshot particle integration](SILK.md).
Each 512 × 320 full-resolution attachment occupies 1,310,720 logical
bytes. Scratch figures exclude input, output, driver padding and the
example's separate 2,621,440-byte storage buffer for HDR capture.
Export HDR pairs reads that buffer through an equally sized staging
allocation. Each row-major pixel contains source RGBA followed by
composed RGBA as eight little-endian binary16 values. The measurement
pass runs only on capture. It reads uncompressed RGBA16Float.

The [browser test](glow_test.py) compares twelve visible Chromium
screenshots and twelve HDR pair downloads with native wgpu readbacks.
Both matched byte for byte on Linux SwiftShader. For both 1100 and
1550 ms, a NumPy filter applied to the actual source agreed within
0.0078125 linear units across all RGB channels. At 1100 ms half exposure
exactly halved each RGB channel and disabling bloom at unit exposure
reproduced the source. The maximum composed radiance fell from 17.97 at
one level to 15.98 at three as more light reached neighboring pixels.

| Levels | Filter draws | Scratch bytes | Filter handles | Mean RGB change vs 3 | Pixels changing by >8 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | 327,680 | 9 | 4.26 | 29,313 |
| 2 | 3 | 737,280 | 13 | 2.02 | 22,193 |
| 3 | 5 | 839,680 | 17 | 0 | 0 |

The display comparison uses 0–255 channel levels and the maximum channel
change per pixel at 1100 ms. One level uses thresholded half-resolution
extraction alone. Two adds a quarter-resolution layer. Three includes
the eighth-resolution layer and produces the widest halo. Use one for
tight highlights and lower memory consumption. Use three when matching
the original spread matters. The browser checks all 5, 7 or 9 texture
destructions and 14 buffer destructions per session, including four
staging allocations. Both hosts release all 35, 39 or 43 live handles.

| Levels | Native median ms | Chromium median ms |
| ---: | ---: | ---: |
| 1 | 8.46 | 17.60 |
| 2 | 12.81 | 43.55 |
| 3 | 13.95 | 40.30 |

Ten serialized queue waits after one warmup used the stored scene at
1550 ms. They cover filtering, linear composition and final grade,
excluding animation, scene rendering, metering and readback. Native
reuses a prepared plan. Chromium includes WASM planning, view acquisition
and the status text update. These are software wall times on a shared
guest. In another Chromium run the medians were 55.95, 27.45 and
20.50 ms respectively. Contention makes the browser ordering unreliable.
No physical GPU measurements were taken.
