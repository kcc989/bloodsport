# Flight · Motion from two mesh poses

![Folded paper bird above the bridge](evidence/flight-2-1-6.png)

[Motion display](evidence/flight-2-3-6.png) ·
[Without depth rejection](evidence/flight-2-2-7.png)

Run the [field commands](README.md) and open
[Flight](http://127.0.0.1:8765/transit.html?flight). Choose **Motion
vectors** and step through each fold. Compare **Paired poses** to
**Rigid only**, which moves the object while ignoring its previous
wing shape. **No depth rejection** shows how a previously covered
background picks up the color of the bird. At frame 8 the tail triangle
drops out and the app starts a new history.

For skeletal animation with a CC0 humanoid and device recreation, see
[Stride](stride/README.md).

## Drawing a motion pass

[Blood helpers](../../../packages/gfx/motion.blood) ·
[Shader](../../../packages/gfx/motion.wgsl) · [Frame plan](flight.blood)

* Supply matching object-space vertices as current XYZ and previous XYZ,
  six interleaved floats per vertex. Use the pose that actually produced the
  stored history. Repeat local positions for rigid objects. A morph or skin
  evaluator can supply already deformed positions. Vertex correspondence
  and pose storage belong to the application.
* Bind a 192-byte uniform at group 0 binding 0. Use `gfx.motion_upload` with
  two column-major local-to-clip transforms, **without jitter**, and two
  four-component rows giving positive linear depth when dotted with the
  corresponding local homogeneous positions. Use WebGPU clip depth in
  [0,w]. Supply the actual attachment size. Jitter is the raster displacement
  applied to geometry in pixels, right and down positive. An offset applied
  to sample positions instead has the opposite sign.
* Draw indexed triangles with `gfx.motion_layout()` on a single-sample HDR
  pipeline. Match the color pass's depth, raster displacement, coverage and
  culling. Use a fresh depth attachment or clear it between passes. Clear
  motion to zero for missing surfaces or render background motion first.
  The shader projects the previous correspondence with perspective-correct
  interpolation **before** dividing by previous w. Its output feeds
  [temporal resolve](TRANSIT.md) unchanged. Off-frustum previous positions
  and invalid depths have zero confidence. Disocclusion is checked by the
  resolve against previous linear depth.
* A missing or mismatched generation sets zero confidence. On such frames
  previous transform and depth can be empty. Still bind the full vertex
  stride and use current positions for both halves. Reset history on
  topology changes, camera cuts, resizes and device replacements. Recreate
  device-owned resources and clear the new history before the first read.
  Only promote poses and generations after a successful submission.

The motion convention comes from Bloodshot's MIT
[motion_vectors](../../../vendor/bloodshot/src/mac/shaders/pathtrace_svgf.metal.inc#L74)
at 9cd73ba. See [reuse record](../reuse.json). Here indexed rasterization
provides the surface correspondence that the film renderer reconstructs
from path hits. The original 12-vertex paper model has one morph target
and two perspective shots. No external art or lit-material changes are
required.

## Reference and boundaries

The [CPU check](flight_test.py) independently rasterizes the two poses
in double precision. It chooses the nearest triangle, reconstructs the
old point with perspective weights and projects it back onto the old
pixel grid. It compares all moving frames at both sizes, keeping samples
with all three screen barycentric weights above .03 to avoid boundaries.
In the debug display, R and G store 128 plus twice X and once Y,
respectively. Blue stores 96 times predicted linear depth. Black marks
invalid motion. The following errors include half-float storage, raster
precision and the 8-bit display encoding. Whole-pixel Y encoding rounds
many 1.5-pixel vertical translations at half resolution.

| Width | Samples | Mean absolute XY error in pixels | Max XY error | Mean absolute depth error |
|---|---:|---|---|---:|
| 320 | 9,292 | .087 / .324 | .295 / .703 | .00184 |
| 640 | 37,338 | .087 / .175 | .313 / .726 | .00183 |

The scene has no jitter or changing illumination. This isolates
correspondence from anti-aliasing. History weight is .8, neighborhood
clipping is disabled and the background is stationary. [Tests](flight_test.py)
compare displayed RGB decoded to linear against the current pose. In
previously occupied pixels now showing background, mean frame RMSE with
depth rejection was zero at both sizes. Allowing either layer through
gave .379 and .392. On interior wing pixels at 640, paired positions
gave .0125 versus .0136 for rigid motion and .0380 with depth rejection
disabled. A wrong correspondence can still have low color error when
the depth test discards it. Use the vector check to judge geometry.

The extra geometry resources are a 288-byte pose buffer, 108-byte index
buffer, 192-byte uniform, one shared Depth32Float target (960 KiB at
640×384), three pipelines and three groups including the debug view.
Total upload per resolved frame is 528 bytes. There are six draws
including background and presentation, versus three for current alone.
Motion and color use the same opaque coverage. Alpha-tested geometry
would need matching discard logic. This test covers a morph, not a
skeletal asset. It does not establish quality under changing materials,
transparency or abrupt lighting, and it does not simulate device loss.

The native host released all 27 handles at both sizes. Chromium recorded
15 buffers and 15 textures created and destroyed over three builds.
All 42 Flight canvas RGB comparisons matched native byte for byte,
including resets and resizes. On Linux SwiftShader, median wall time
over 14 non-cut frames at 640×384 went from 44.9 to 75.3 ms native
and 54.1 to 81.1 ms Chromium for current alone versus paired history.
This includes planning, background, geometry, presentation and waiting
for queue completion. Readback is excluded. These software measurements
include the extra motion and resolve draws and depend on shared CPU load.
