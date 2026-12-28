# Transparent particle ordering

Use the [gallery build and server](README.md), then open
[500 particles](http://127.0.0.1:8765/vesper.html?order=500) or
[5,000 particles](http://127.0.0.1:8765/vesper.html?order=5000). Click to
move the camera. Change the dropdown while paused to compare blend order.
The [native host](native/vesper.blood) runs both cases with
`examples/draw/field/native.sh --vesper`. For a selective SDK install choose
`gfx` with the `commands` and `shaders` adapters.

| Source order, 500 | Back to front, 500 |
|---|---|
| ![Direct](evidence/order-500-0.png) | ![Sorted](evidence/order-500-2.png) |

The [Orrery](ORRERY.md) plume uses linear premultiplied source-over.
Submitting whole color batches in emitter order makes the mist obscure
some nearer sparks. **Compact** retains that layering. **Back to front**
orders the projected discs by positive camera depth. Moving the camera
changes that order even when the world buffer is frozen.

| Full sort, 5,000 | First 1,250 visible slots, then sorted |
|---|---|
| ![Sorted layers](evidence/order-5000-2.png) | ![Budgeted layers](evidence/order-5000-3.png) |

**Sort first 25%** retains the first visible records in caller order up to
one quarter of capacity. It demonstrates how an aggressive budget can lose
entire layers. Put important records first or keep the full budget when
all layers contribute. The larger fixture repeats the seeded burst at
ten offsets with smaller diameters. Pairs share X and Z to stress exact
ties under yaw. These are overlapping synthetic layers.

## Integrating the pass

The [Bloodshot sampler](../reuse.json) emits in birth order. Silk compacts
128 records in source order. This [compute shader](../../../packages/gfx/particle_order.wgsl)
also preserves source order across contiguous runs and adds optional stable
radix sorting. It has no scene, time, camera or pipeline policy.

1. Project world records with [Orrery](ORRERY.md) or supply screen-space
   records yourself. Provide finite XY and diameter in pixels, positive
   linear axial depth and premultiplied RGBA. Supply the same extent as the
   soft draw and stored depth target. Candidates must be alive, have
   positive alpha and diameter, and touch the viewport with their padded
   bounding square. This conservative test ignores opaque depth and
   per-fragment opacity. It assumes discs, so use [Silk](SILK.md) for trails.
2. Bind a 32-byte uniform, read-only source records, separate writable
   destination records and a writable indirect buffer at group 0 bindings
   0–3. Allocate 64 bytes per record and
   `gfx.particle_order_bytes(capacity)` bytes for indirect arguments and
   scratch. Choose capacity from 1 through 8,192. The single 64-lane
   workgroup uses 4,160 bytes of shared counters.
3. Call [gfx.order_particles](../../../packages/gfx/order.blood) with the
   CPU payload, command slice, payload byte offset, uniform and compute
   group handles, capacity and `ParticleOrder`. Count and budget may each
   be zero through capacity. Invalid parameters return zero. On success
   place the upload before other dispatches and the dispatch after
   projection. Skip this step for a direct draw. Reuse the result while
   the projected buffer, extent and selection settings remain unchanged.
4. Bind the destination as the record stream in your own render group.
   Use `gfx.draw_indirect` with offset zero for six vertices per instance.
   Keep the indirect buffer separate from the draw group. The example
   uses the same premultiplied pipeline in all four modes. Keep compaction
   alone for caller-defined order or when sorting has no visual benefit.

The first four indirect words are [6, drawn, 0, 0]. Word 4 counts candidates
before budgeting. Word 5 flags an undersized binding when the header fits.
Words 6 and 7 are reserved. The next `drawn` words identify source slots
in draw order. Other scratch and destination tails are unspecified.
An empty selection resets the indirect count. Eight stable 4-bit passes
order positive float depths farthest first, retaining source slot order
for ties. The pass leaves source records intact. Center depth is exact
for the camera-parallel discs used here. Intersecting tilted geometry
and volumetric transparency need a different method.

## Measurements

The [test](order_test.py) checks indirect arguments and source indices
against a stable CPU sort. Native destination bytes matched the gathered
source records exactly. At the center camera, 492 and 4,920 records passed
visibility. The larger sort preserved 4,428 adjacent equal-depth pairs.
Returning to the same view reproduced the indices and pixels, and expiry
cleared both draw counts. All 16 Chromium canvas captures agreed with
native SwiftShader within one RGB code. Compact and direct images matched
exactly at the center camera.

A float64 CPU source-over reference samples 704 pixels in the open center
above the floor, starting from the captured empty scene. It uses the
independently sorted order and excludes vane silhouettes. The GPU blends
into RGBA16Float. Errors below are mean absolute 8-bit RGB codes.

| Slots | Direct error | Sorted error | Peak sorted error | Full-frame pixels changing by >8 codes, center / moved |
|---|---:|---:|---:|---:|
| 500 | 12.12 | 0.075 | 4 | 13,953 / 18,217 |
| 5,000 | 2.86 | 0.103 | 5 | 1,688 / 2,227 |

The last column compares source order with full sorting in any RGB channel.
Quarter budgets changed 37,649 and 53,951 pixels by that threshold relative
to full sorting. They intentionally trade away image quality.

The sample reserves six extra handles for switching policies and releases
all 23 on teardown. The three extra buffers cost 72 × capacity + 64 bytes
(36,064 or 360,064 bytes). The camera-only packet grows from 11 to 13
commands, adding one 32-byte upload and a dispatch. The indirect draw
replaces the direct draw. Both use one queue submission. Readbacks are
test-only. Browser cleanup checks eight persistent buffers, six staging
buffers and two textures per size.

### Software timings

Median milliseconds across eight samples following one warmup on Linux
x86-64 SwiftShader, Blood 0.0.25, wgpu-native 29.0.1.1 and Chromium
156.0.8078.79. The isolated columns time one upload and dispatch against
the frozen projected burst. Frame columns include camera updates,
projection, opaque rendering, particle drawing and presentation encoding.
All include host command generation, submission and queue wait. They
exclude simulation, readback and browser display latency.

| Host | Slots | Compact only | Compact + sort | Direct frame | Compact frame | Sorted frame |
|---|---:|---:|---:|---:|---:|---:|
| Native | 500 | 0.298 | 0.867 | 104.84 | 94.61 | 78.85 |
| Native | 5,000 | 0.934 | 3.315 | 237.54 | 161.27 | 131.76 |
| Chromium | 500 | 2.70 | 2.65 | 67.85 | 71.10 | 73.35 |
| Chromium | 5,000 | 2.85 | 5.80 | 119.90 | 126.55 | 125.00 |

These gallery runs share CPU resources. Frame timings varied enough to
reverse rankings between runs. In a separate native run at 5,000 slots,
direct took 99.95 ms and sorted took 108.47 ms. Choose sorting for
source-over accuracy. Only 1.6% of slots were removed at the center view,
so the example gives little reason to compact for speed. The one-workgroup
algorithm bounds synchronization and scratch at the expense of parallelism.
Measure on target hardware before choosing it for a large workload.
