# Camera detail for animated meshes

The [shared-pose test](MOVING.md) reduced skinning work while the camera
still drew over four million triangles at 1,000 actors. Here the caller
selects an index range by projected size and leaves every shadow caster
at full detail. The reference uses full geometry for both passes.

| Full detail | Camera LOD |
|---|---|
| ![200 actors at full detail](evidence/pixels-full.png) | ![60 fine and 140 simplified](evidence/pixels-lod.png) |

## Reproduce

Use the [dynamic demo prerequisites](DYNAMIC.md), including meshoptimizer
0.2.30a0, and run `examples/rig-view/morph.sh --pixels` at a committed
revision. The standalone SDK test builds native and WASM and compares the
native RGBA captures and real browser compositor screenshots. Look for
`pixels-native.txt`, `pixels-web.json`, `pixels-quality.json` and the
corresponding images in `target/rig-view`.

For the interactive version run

```sh
examples/rig-view/build.sh
python3 examples/rig-view/knight.py --morph --mixed
python3 -m http.server 8765 --bind 127.0.0.1 --directory target/rig-view/web
```

Open [camera detail](http://127.0.0.1:8765/compact.html?pixels), choose
200 actors and move the camera slider. Toggle LOD to inspect changes at
the same distance or advance the animation with Next pose.

## Application choices

* `gfx.projected_height(camera, viewportHeight, sphere)` returns the
  projected vertical diameter before viewport clipping. Supply an
  orthonormal camera and the framebuffer height in physical pixels.
  The perspective calculation includes the sphere's vertical offset
  from the optical axis. Near-plane intersections return None.
* `gfx.fine_detail(height, previous, lower, upper)` switches to fine at
  the upper threshold and to coarse below the lower one. Unknown sizes
  and invalid thresholds fall back to fine. Store history per source
  actor, independently of visibility compaction, palette sharing and
  draw order. Clear it when recycling an ID. This estimates size, with
  no guarantee of a maximum geometric or visual error.
* This example uses 8 and 10 pixels, starts coarse and measures a nominal
  sphere of radius one model unit scaled with each actor. A fixed nominal
  size avoids motion from a swinging limb changing the selection. The
  [separate visibility bounds](COMPACT.md) include deformation. The
  camera retreats along its optical axis with the original near grid
  inside the view. Both comparisons use the same stable fine-first
  partition of placement rows and the same animation phases.
* Use the [existing index split](DYNAMIC.md#geometry-detail). For shared
  poses the fine instance count refers to placements, not palette rows.
  Set `LitDraw.fine_shadows=true` or pass the optional browser descriptor
  `{fineIndices:12444, fineInstances:count, fineShadows:true}` to keep
  all shadows detailed. The default still follows camera detail. Submit
  a complete frame whenever the split changes. The retained redraw path
  cannot decide whether the old list or split is still appropriate.

## Geometry and transitions

The [CC0 KayKit Knight](CHARACTER.md) has six source primitives with the
same atlas material. The cooker simplifies each primitive independently
and checks the remapped positions, normals, UVs, joints and weights against
the original rows. Both index ranges use the same 3,716 vertices, 41 joints,
two morph channels and texture. This flat-lit example shades with triangle
normals, so shading can change with topology even though the source normal
attributes survive. The split is limited to one material. The simplified
index buffer has SHA-256
`771928847e9893ba708f5be378cf2427a65a3e18c81988626598ed1b571ea539`.

The four camera offsets are 0, 1.6, 7 and 0.25 world units. All actors
advance 11 animation ticks per step. One instanced draw handles each
nonempty camera range and one handles the floor. One full shadow draw,
the compute dispatch and four queue writes stay unchanged. The browser
probe checks index counts, offsets, base instances and dispatch size.

| Actors | Fine counts by offset | Full camera triangles | Selected camera triangles by offset |
|---:|---|---:|---|
| 50 | 50 / 50 / 50 / 50 | 207,400 | 207,400 at all offsets |
| 200 | 80 / 60 / 0 / 60 | 829,600 | 580,360 / 538,820 / 414,200 / 538,820 |
| 1,000 | 0 / 0 / 0 / 0 | 4,148,000 | 2,071,000 at all offsets |

Counts exclude two floor triangles. In the 200-actor UI test, returning
from offset 7 to 1.6 leaves zero fine actors, whereas moving from 0 to 1.6
leaves 60. Returning to 0 restores 80. This illustrates the hysteresis
band. The transition switches geometry immediately and can still pop.

## Results

All 24 browser captures matched the corresponding native image within one
RGB level per channel. The full and simplified images differ. The test
checks mean absolute RGB difference ≤ 1 level and at most 2% of pixels
changing by over 16 levels in any channel. The following maxima are taken
independently over all four views at 384×216, including background.

| Actors | Mean absolute RGB | Pixels over 16 | Peak channel delta |
|---:|---:|---:|---:|
| 50 | 0.0 | 0 | 0 |
| 200 | 0.35103 | 554 | 198 |
| 1000 | 0.79717 | 1230 | 184 |

[Raw results](evidence/pixels.json) include CPU preparation, uploads, encoding,
skin, shadow, camera and queue completion times. The table gives medians in
milliseconds for the last three paired views, after the initial warmup.
Order alternates between full and selected geometry. These are short runs
on a shared SwiftShader software Vulkan machine with wgpu-native 29 and
Chromium. See the [clock boundaries](DENSE.md#measurement). Both paths
perform the same size tests and partition before drawing.

| Host | Actors | Camera full | Camera LOD | Wall full | Wall LOD |
|---|---:|---:|---:|---:|---:|
| Native | 50 | 89.6 | 75.1 | 189.9 | 159.3 |
| Native | 200 | 197.5 | 182.8 | 494.7 | 459.1 |
| Native | 1000 | 826.9 | 532.4 | 1662.8 | 1188.2 |
| Browser | 50 | 120.9 | 112.8 | 331.2 | 291.7 |
| Browser | 200 | 435.4 | 182.4 | 753.1 | 551.5 |
| Browser | 1000 | 745.1 | 714.0 | 1426.1 | 1623.3 |

At 1,000 actors the native camera median dropped by 294.5 ms. The browser
camera median dropped by 31.1 ms and the browser wall median rose by
197.2 ms. At offset 7 the unchanged browser shadow workload measured
520.3 ms in the reference and 1,310.5 ms in the selected run. Even the
identical 50-actor control had different timings. These observations
support a reduction in submitted camera triangles. They provide no
guarantee of a frame-time improvement. Hardware GPU performance, displays
at other resolutions and content with multiple material ranges remain
untested.
