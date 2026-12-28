# Studio lighting

![Running Knight with warm moving point light and blue key](evidence/studio.png)

This optional example uses the same [CC0 KayKit character](CHARACTER.md).
The Blood application supplies light parameters, animation, orbit and strip
geometry. The two backends share the WGSL shader and rendering order.

## Run and interact

With the [normal prerequisites](README.md) plus NumPy and Pillow, build
and import the pinned GLB. Only the importer needs the network on first use.

```sh
examples/rig-view/build.sh
python3 examples/rig-view/knight.py
RIG_STUDIO=1 RIG_LOW=1 examples/rig-view/native.sh --window
python3 -m http.server 8765 --bind 127.0.0.1 --directory target/rig-view/web
```

Open [studio](http://127.0.0.1:8765/?mesh=studio&shadow=512) in WebGPU.
Move to orbit, click and drag across the image to scrub, then click to play.
D switches directional light, P switches point light, T switches the trail
and S toggles shadows. The window also supports 1/2/3 for 1/10/50 instances.
Remove `RIG_LOW` or `shadow=512` to switch to 1024² shadow depth.
[Native window proof](evidence/studio-x11.png).

For automated checks run `examples/rig-view/studio.sh` with the same
SwiftShader setup as the character comparison. This includes Chromium
page input, six native/browser pairs for each of two materials, cache
reopening, coverage and optional pass timestamps. The second configuration
uses BGRA input, repeat addressing, back-face culling, additive blending and
depth-independent strips. Use `&bgra&cull=back&blend=add&overlay` or set
`RIG_BGRA=1 RIG_CULL=1 RIG_ADD=1 RIG_OVERLAY=1` to try it.
The optional X11 proof in the README accepts `RIG_STUDIO=1 RIG_LOW=1`.

## Reusable API

| Setting | Native LitAtlas | Web litTarget |
| --- | --- | --- |
| Packed texture | LitRGBA8, LitSRGB8, LitBGRA8 | atlas.format rgba8unorm, rgba8unorm-srgb, bgra8unorm |
| Sampling | LitNearest, LitLinear | filter nearest, linear |
| Address U and V | LitClamp, LitRepeat | address clamp-to-edge, repeat |
| Cull camera and light | LitTwoSided, LitBack, LitFront | cull none, back, front |
| Premultiplied strip blend | LitOver, LitAdd | blend over, add |
| Strip depth | overlay false, true | overlay false, true |

All formats require four tightly packed bytes per pixel. sRGB input uses
the device's automatic decode. Output encoding depends on the selected
target. The sample uses UNORM throughout. No mipmaps or PBR are provided.
Opaque indexed geometry uses less depth with writes. Strips use less-equal
or always, without depth writes. The sample sorts its nonintersecting trail
by path order. For overlapping source-over particles supply back-to-front
order. The renderer performs no transparency sorting or collision handling.

Enable `smooth` on a compute-skinned target. Use `gfx.normal_lane` to
pack the three bind-normal components in the upper 16 bits of the first
three joint words. Lower bits remain palette indices. These rows require
the smooth GPU route. It transforms normals with weighted linear joint
matrices and normalizes after interpolation. Use rigid or uniformly scaled
joints. Nonuniform scaling would need inverse-transpose transforms. The
normal scratch area adds 16 bytes per vertex per instance on the device.

Provide `gfx.Lighting` with view.focus.w set to 1 as the constants for
`lit_encode` or `submit`. Send exactly 160 + 48 × count bytes. The other
path retains its 112-byte LitView with focus.w zero. Set view.sun to a
nonzero world direction toward the light and a positive shadow extent.
directional stores RGB intensity and ambient strength. point stores world
position and radius, radiance its RGB strength. Only the directional light
casts shadows. Supply up to 64 straight-RGBA strips with world XYZ and
half-width at each endpoint. Equal endpoints create a soft particle.
The shader premultiplies fragment colors. Translucent draws use the same
depth attachment immediately after the opaque pass. Resources follow the
[cache and transfer contract](CHARACTER.md).

## Timing and coverage

`native.sh --timer` requests TimestampQuery only when available. It resolves
six pass-boundary ticks into 48 bytes after each frame and uses the queue
timestamp period. The completion column times application preparation
through blocking device completion, including query resolve when enabled.
It excludes mapping the results. Invalid intervals report null. Adapters
without timestamp support report only completion. Each p95 uses 20 frames
after five warmups at 960×540. Stage percentiles should not be added.

`native.sh --coverage` counts rasterized character samples with additive
1/255 red, depth disabled, without floor or particles. It fails at saturation.
This measures geometric overlap before depth rejection. It cannot determine
how many normal shader invocations early depth testing avoids. In the
[software run](evidence/studio.json), tick zero with 50 characters covered
44,931 pixels. Back-face culling reduced samples from 156,677 to 78,863
while leaving that footprint unchanged. The source material is double-sided,
so culling remains optional. Equal coverage does not imply identical colors.

SwiftShader software Vulkan, 512² shadow map, two-sided RGBA8.

| Characters | Completion | Skin | Shadow | Camera with strips |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 50.92 | 0.72 | 5.13 | 47.33 |
| 10 | 80.63 | 6.91 | 24.43 | 67.73 |
| 50 | 252.91 | 27.11 | 65.60 | 170.09 |

## Apple Silicon benchmark

Use macOS 15+ arm64, Blood 0.0.25 on PATH, LLVM Clang 19 on PATH, Xcode
command line tools and the extracted wgpu-native v29.0.1.1 macOS aarch64
release. This offscreen benchmark does not require SDL. Omit RIG_STUDIO
to benchmark the generated robot without optional Python packages.

```sh
export WGPU_HOME=/absolute/path/to/wgpu-macos-aarch64-release
RIG_STUDIO=1 RIG_LOW=1 examples/rig-view/metal.sh --benchmark
```

Check adapter and type in the output. Raw samples are saved in
`target/rig-view-metal/timer.log`. The executable and Blood library were
cross-linked on Linux for arm64 using the [existing cross-check](README.md)
with `--benchmark-build` and no SDL. Execution on Metal remains unverified.
