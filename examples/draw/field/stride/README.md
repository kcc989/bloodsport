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

Open [Stride](http://127.0.0.1:8765/). Step through the 16 poses or play
at 80 ms per step. Samples are 50 ms apart in clip time. Compare the arms
and feet with **Rigid only**, which applies the prior object transform
to today's skeleton. Try **Recreate device** mid-stride.

## Integration

The [Blood application](main.blood) holds the loaded mesh on the CPU.
It passes explicit current and prior clip samples to
`animation.sample_skin`, then uses `animation.skin_positions` with each
41-joint palette. Both passes use the same 3,716 vertices and 4,148 indexed
triangles. Each vertex carries two local XYZ positions. The application
uploads the paired stream and both unjittered object-to-clip transforms.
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
  The remaining discrepancies are unresolved.
* This comparison uses no jitter or neighborhood clipping, history
  weight .8 and depth tolerance .01 + .01 times predicted depth.
  Against fresh linear RGB decoded from the display, mean frame RMSE on
  visible interiors was .0814 paired, .1577 rigid and .0923 without
  depth rejection. On measured newly exposed background, paired RMSE
  fell from .3502 without rejection to zero with rejection. Lighting
  changes, nearby surfaces and silhouette errors can still leave trails.
* All 40 visible Chromium comparisons were within one RGB code of native.
  Both hosts released 27 handles per device. Chromium counted ten created
  and destroyed textures and ten created and destroyed buffers across
  both devices.

At 640×384, the app uploads 89,424 bytes per frame and 49,776 bytes of
indices at creation. Both timing modes include both CPU skin evaluations.
The paired pass adds a second background and geometry draw plus a resolve.
For 15 non-initial samples per mode, Linux SwiftShader median frame time
went from 23.6 to 68.3 ms native and 33.3 to 93.4 ms Chromium. Native
paired planning including palette export took .183 ms median. These wall
times include queue completion and exclude readback. Shared CPU load can
change them substantially. GPU skinning and physical hardware were untested.
