# Stride · Motion from two skeletal poses

![KayKit Knight in the paired motion pass](evidence/web-1-2-1.png)

[Paired poses](evidence/web-1-7-1.png) ·
[No depth rejection](evidence/web-2-7-1.png) ·
[Motion display](evidence/web-3-7-1.png)

## Run

This optional example uses the [field prerequisites](../README.md) and
the [CC0 KayKit Knight importer](../../../rig-view/CHARACTER.md).
The build reads a cached GLB or downloads it on first use. The importer
pins revision 672074b73ba276876a19e8816ecdc5241817ab47 and verifies
SHA-256 60428e3abc09ba83e595d256e3af8c5c976b46cdae599f0802fc82b4a3445168.
The model stays in the build directory. The example uses custom faceted
shading and the original Running_A clip. Run from the repository root.

```sh
examples/draw/field/stride/build.sh
examples/draw/field/stride/native.sh
python3 examples/draw/field/stride/reference.py
python3 examples/draw/field/stride/check.py
python3 -m http.server 8765 --bind 127.0.0.1 --directory target/stride/web
```

Open [CPU skinning](http://127.0.0.1:8765/) or [GPU skinning](http://127.0.0.1:8765/?gpu). Step through the 16 poses or play
at 80 ms per step. Samples are 50 ms apart in clip time. Compare the arms
and feet with **Rigid only**, which applies the prior object transform
to today's skeleton. Try **Recreate device** mid-stride.

## Integration

The [Blood application](main.blood) holds the loaded mesh on the CPU.
It passes explicit current and prior clip samples to
`animation.sample_skin`, then uses `animation.skin_positions` on the CPU
or uploads two 41-joint palettes for compute skinning. Both passes use the same 3,716 vertices and 4,148 indexed
triangles. Each vertex carries two local XYZ positions. Both routes
use the same paired stream and unjittered object-to-clip transforms.
The orthographic camera uses positive linear depth in alpha.
[Flight](../FLIGHT.md) supplies the shared draw schedule, including
[mesh motion](../../../../packages/gfx/motion.wgsl) and
[history resolve](../../../../packages/gfx/temporal.wgsl).
See the [Bloodshot source record](../../reuse.json) for the pinned
MIT loader, transform and motion conventions.

Keep the prior pose tied to the last accepted submission. The history slot
alternates separately from sample time. A zero or different previous
generation disables correspondence, duplicates the current pose and
clears the sampled history. Start a new generation on a cut, device change
or topology replacement. Rebuild the index and vertex buffers when the
mesh changes. Stride keeps a fixed mesh. Flight exercises a triangle-count
change. The browser destroys the old GPU device, requests another and
rehydrates the resources while retaining the CPU rig. Both hosts compare
the first rebuilt frame against the fresh pose at frame 7. Unexpected
device loss and automatic recovery are outside this example.

## Checks and limits

* The [NumPy reference](reference.py) reads positions, joints and weights
  from the converted GLB and evaluates both uploaded vertex poses from
  exported palette rows in double precision. Maximum absolute component
  error across 118,912 positions was 4.19e-7 or less. This checks skinning
  and correspondence. The reference shares the animation sampler.
* CPU rasterization and the motion display disagreed on coverage at
  4–19 pixels per 640×384 frame. On 332,930 triangle-interior samples,
  mean absolute X/Y error was .249/.273 pixels. The 99th percentile
  was .501/.502 pixels, including whole-pixel display quantization.
  Blue stores previous depth times 96 and had p99 depth error .00543.
  **29 samples exceeded one pixel**, 23 near a depth discontinuity
  (3×3 depth range above .02). Maximum X/Y error was 31/28 pixels.
  A fixed-point replay explains these differences on the tested adapter.
  See [coverage and clipping](#coverage-and-clipping).
* This comparison uses no jitter or neighborhood clipping, history
  weight .8 and depth tolerance .01 + .01 times predicted depth.
  Against fresh linear RGB decoded from the display, mean frame RMSE on
  visible interiors was .0814 paired, .1577 rigid and .0923 without
  depth rejection. On measured newly exposed background, paired RMSE
  fell from .3502 without rejection to zero with rejection. Lighting
  changes, nearby surfaces and silhouette errors can still leave trails.
* The readback of the actual GPU vertex buffer on native and Chromium
  differed from CPU skinning by at most 5.97e-8 per component. The largest
  vertex motion discrepancy against projected double-precision poses
  was .000115 pixels or less. Across 16 native frames the two skinning
  routes produced identical 8-bit motion displays, including the same
  outliers. Paired history differed by one code in 11 RGB channels.
* All 112 Chromium captures were within one RGB code of native. Release
  took 27 handles to zero on CPU and 32 to zero on GPU. Chromium tracked
  ten textures across two devices per route. Buffer creates and destroys
  balanced at ten for CPU and 32 for GPU, including 16 staging buffers
  for vertex checks.

## Using the compute pass

[Blood helpers](../../../../packages/gfx/motion_skin.blood) ·
[WGSL](../../../../packages/gfx/motion_skin.wgsl)

1. Allocate a separate vertex buffer with `gfx.motion_layout()` and
   24 bytes per vertex. Supply five distinct handles and the exact mesh
   dimensions in `gfx.MotionSkin`. Append `gfx.motion_skin_create` with
   the shader index. Check the returned command count. Zero indicates
   invalid arguments or insufficient command space.
2. Upload the immutable bind stream once. It matches the lit renderer's
   48-byte bind ABI. Each row contains three f32 position components, four
   u32 joint indices (low 16 bits), four f32 weights and one ignored color
   word. Validate finite positions and transforms, every index in range
   and nonnegative weights summing to one within .0001. Invalid influences
   can collapse vertices to zero in the shader. Reject them before drawing.
3. Upload current then previous `gfx.Joint` palettes in one storage buffer.
   Each joint contains three affine rows of four f32 components, including
   translation in W. On invalidation duplicate the current palette and
   reset both motion and history. For topology changes dispose the old
   resources and rebind the new mesh.
4. After all uploads and before rendering, append
   `gfx.motion_skin_dispatch`. It schedules one thread per vertex in
   groups of 64 and a storage-to-vertex copy. Both draws use that vertex
   buffer. No readback is needed for rendering.
5. Use `gfx.motion_skin_release` for the five handles and dispose the
   vertex buffer separately. Keep the descriptor unchanged throughout.
   Check stream validation and device errors on submission.

The pass needs three storage bindings, 64 compute invocations per group
and enough storage binding space for each allocation. The portable
command limit is 128 MiB per buffer, allowing up to 2,796,202 vertices
and 65,536 joints. Respect any lower adapter limits. The pass supports
linear blend skinning on one mesh. It does not compute morph offsets,
normals or tangents.

## Transfer and timing

The [native script](native.sh) and [Chromium test](check.py) exercise both
routes. For 3,716 vertices the GPU route adds 178,368 immutable bind bytes
at creation. Both routes upload 49,776 index bytes once. Per paired frame
the CPU route uploads 89,184 position bytes plus 240 uniform bytes. The
GPU route uploads 3,936 palette bytes plus the same uniforms, a 95.3%
reduction. It still copies 89,184 bytes on device.

| 640×384 paired history | CPU skin | Compute skin |
|---|---:|---:|
| Native planning including reference rows | .111 ms | .044 ms |
| Native total | 32.4 ms | 49.5 ms |
| Chromium total | 96.8 ms | 63.4 ms |

Linux SwiftShader medians cover 15 non-initial frames per route from
planning through queue completion. They exclude readback. A separate
native measurement repeated 32 commands or command pairs per submission.
Median wall time per copy was 6.47 μs, and per dispatch plus copy it was
1.01 ms. These include submission and synchronization overhead. The two
routes ran sequentially on shared CPUs. Their opposite timing trends
do not establish a general frame-time win. Hardware GPU timing remains
unmeasured.

## Coverage and clipping

The continuous reference evaluates triangle edges at pixel centers using
double-precision projected positions. A sample inside a back triangle can
lie just outside a foreground edge. A small change to raster coverage
can therefore change which moving surface supplies the vector, even when
the sample is far inside the first triangle.

The [reference](reference.py) also tests a fixed grid using integer edge
equations, winding-aware top-left ownership and nearest-depth selection.
It rounds current screen XY to sixteenths of a pixel before evaluating
the interpolation planes. Previous projections remain unsnapped. This is
an empirical SwiftShader model. Other adapters can have different subpixel
precision. To require the measured fit after the native captures, run

```sh
python3 examples/draw/field/stride/reference.py --swiftshader
```

On all 16 original frames the fixed model matched the foreground mask.
On the **same 332,930 samples** as the continuous model, the maximum
component error fell to .516 pixels including the whole-pixel display
rounding. Every one of the 29 original outliers changed predicted surface.
26 switched triangles and three became stationary background. For example,
at frame 12, pixel (406, 317), continuous coverage selected triangle 3323
with motion (−30.98, −27.92), while the fixed model and rendered output
both gave background motion (0, 0). The test writes
`target/stride/coverage.json` with frame, X, Y, continuous triangle,
fixed triangle (−1 for background) and fixed maximum XY error per original
outlier. Triangle IDs are CPU predictions. The GPU comparison uses motion,
depth and coverage, without an explicit GPU triangle ID attachment.

### Mirrored near clip

![Reflected pose with previously clipped samples in black](evidence/mirrored-cut.png)

Choose **Mirrored near clip** and step through the sequence. Both views
reflect clip X, reversing winding with culling disabled. Linear near depth
moves from 1.65 to 2.09 at frame 8, then recedes. Each pose uses its own
near plane. The current clip Z is (linear depth − near) / 4. The pass
keeps linear depth independent of this change. Blue is stationary
background. Black marks a visible point with no valid previous projection.

The independent continuous check compares interpolated current depth
to the plane at each pixel. It uses a .002 depth guard at both cuts and
requires all three current barycentric weights above .06 when evaluating
motion. Of 44,853 predicted invalid previous projections, all were rejected.
Of 231,306 predicted valid ones, nine were black and 51 had a motion
component error above one pixel. These counts include samples where
different surfaces win coverage.

The fixed replay clips triangle coverage before snapping and uses the
original triangle's snapped interpolation planes for depth and previous
position. Across the moving frames it matched both the foreground and
validity masks. Maximum component error over 349,009 retained projections
was .827 pixels. All 32 mirrored Chromium captures matched native RGB
exactly across CPU and GPU skinning. These checks cover an orthographic
reflection and a moving near plane. They do not test eye-plane crossings
or establish whole-frame performance.
