# Transit · Reprojecting a moving image

![Eight jittered samples with guarded history](evidence/transit-2-1-7.png)

Watch the windows to the left of the tram. With the same motion vectors
but a permissive depth test and no clipping, old windows remain on the sky.

![Unchecked history](evidence/transit-2-2-7.png)

[16-sample reference](evidence/transit-2-3-7.png) ·
[Guarded half-pixel pan](evidence/transit-2-1-15.png)

For indexed geometry and previous morph poses, see [Flight](FLIGHT.md).

Run the [field commands](README.md) and open
[Transit](http://127.0.0.1:8765/transit.html). Step through either pan,
compare modes, clear history at the current pose or switch target size.
Use `examples/draw/field/native.sh --transit` after building to regenerate
just the native sequence. The full check reads all 160 native captures
and compares 28 visible Chromium canvas captures, including both resizes
and a manual reset. The example uses original procedural geometry.

## Using the resolve in another application

[Blood API](../../../packages/gfx/temporal.blood) ·
[WGSL](../../../packages/gfx/temporal.wgsl) ·
[Example schedule](transit.blood)

1. Allocate four equal-sized, single-sample RGBA16Float textures with
   `gfx.hdr_texture`. Write opaque scene-linear RGB and positive **linear
   depth** in alpha to current. Set zero depth for pixels without history.
   The two alternating history textures have the same encoding. Supply
   finite values representable in half precision.
2. Write motion at the same visible sample as current. XY is the previous
   minus current **unjittered** projection in pixels, right and down positive.
   Z predicts that surface's previous linear depth in the history units.
   W is confidence from zero to one. Include object and camera motion.
   Use zero confidence for new objects or unreliable correspondences.
3. Create a 16-byte uniform and an offscreen HDR pass pipeline with the
   supplied shader. Make two `gfx.temporal_group` bindings for alternate
   previous textures. Initialize newly allocated previous with
   `gfx.temporal_clear` before reading it. Pass `cut=true` to
   `gfx.temporal_style` for the first frame and any discontinuity. This
   copies the new sample with zero history weight.
4. Append `gfx.temporal_resolve` with the other history texture as output.
   Submit, then swap only on success. Use the resolved RGB before tone
   mapping and UI. Replace alpha for presentation since it holds depth.
   Here depths 2 and 8 both saturate to opaque in the unorm output.
5. On resize or device replacement dispose groups before their dependencies,
   rebuild the resources and restart history. Do the same reset after a
   seek, camera cut or incompatible exposure change. The pass has no clock,
   scene state or implicit frame counter.

The shader rejects off-image reprojections. Each of four bilinear taps
must have positive depth within `absolute_depth + relative_depth * predicted`
of the prediction. The accepted footprint scales the weight along with
confidence. Optional clipping limits previous RGB to the current 3×3
neighborhood. The result retains **current** depth. Transit uses 0.01
absolute and relative tolerance. Its eight stratified offsets use prior
weight k/(k+1) for shot frame k. A manual clear overrides that frame's
weight only. Restart resets the schedule too.

The motion convention follows Bloodshot's MIT
[motion_vectors](../../../vendor/bloodshot/src/mac/shaders/pathtrace_svgf.metal.inc#L81)
at 9cd73ba. See the [source record](../reuse.json). The film renderer's
glossy paths and mesh history depend on its path tracer. Transit uses
analytic motion for a sloping track and a panning background, with one
previous resolved frame.

## Quality and cost

[Tests](transit_test.py) decode displayed sRGB to linear RGB. The table
shows mean frame RMSE against an independent 4×4 integration of the same
scene at each pose, excluding the first sample after each cut.

| Width | Pan px/frame | Pixel center | Jitter alone | Unchecked | Guarded |
|---|---:|---:|---:|---:|---:|
| 320 | 1 | .0740 | .0966 | .0427 | .0448 |
| 320 | ½ | .0741 | .0959 | .0480 | .0483 |
| 640 | 1 | .0481 | .0698 | .0338 | .0306 |
| 640 | ½ | .0503 | .0711 | .0397 | .0369 |

The 320-wide unchecked result has lower overall error despite visible trails.
In a five-design-pixel strip of newly exposed background the guarded output
matched the fresh jittered sample exactly. Unchecked RMSE against that
sample was .279 at 320 and .294 at 640. This measures stale color there,
not spatial accuracy. Across the top third at 640, the frame-to-frame
change in reference error after compensating camera motion fell from .0809
to .0159 for the integer pan and .0690 to .0216 for the fractional pan.
An unjittered center sample already has zero change for whole-pixel motion
while retaining jagged cables.

Half-pixel motion repeatedly interpolates history and can blur thin lines.
Similar depths, bad motion, changing reflections and partial coverage can
still leave ghosts. A single depth cannot describe blended transparency.
Composite such content afterward or reject history for it. This scene
tests two depth layers and supplied vectors. Mesh velocity generation,
rotating cameras and dynamic-resolution reprojection remain untested.

The pass needs three sampled textures, one uniform, four group bindings
and one 8-byte color attachment per sample. Respect the device dimension
limit and the command ceiling of 8192 per axis. At 640×384 the four
textures total 7.5 MiB, including 3.75 MiB of history. The demo uploads
48 bytes per guarded frame and issues four draws (scene, motion, resolve,
display) versus 32 bytes and two draws with jitter alone. It releases all
17 handles per build. Chromium tracked 12 texture and six buffer destroys
across three builds. All 28 RGB comparisons were byte-identical.

On Linux SwiftShader at 640×384, median wall time for jitter alone versus
guarded history was 91.8 vs 121.3 ms native and 80.1 vs 153.2 ms in
Chromium. Each mode used 14 non-cut frames, from command planning through
queue completion, excluding readback. This includes the separate motion
draw and display. Shared CPU load affects these software results. Hardware
GPU performance remains unmeasured.
