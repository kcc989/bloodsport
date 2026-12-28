# A spotlight shadow alongside the sun

![Four lights and a shadowed warm cone in Chromium](evidence/spot-controls.png)

| Light on the right, native | Filtered visibility, browser | New pose with fog, browser |
|---|---|---|
| ![Mirrored light](evidence/spot-native-right.png) | ![Mask](evidence/spot-mask-right.png) | ![Fog](evidence/spot-fog.png) |

Use the [material build and local server](MATERIALS.md#try-it), then open
[the spotlight preset](http://127.0.0.1:8765/?mesh=paint&shadow=512&spot).
In SDL press **T** from the paint viewer. Click to pause, move horizontally
to scrub the [CC0 Knight](CHARACTER.md) and use these keys in either viewer.

| Key | Action |
|---|---|
| Y | Move the warm light across the actor and aim it back at the origin |
| D | Show its visibility from black (blocked) to white (visible) |
| U | Bypass the spotlight shadow and mask while keeping the same lights and sun shadow |
| C | Cycle through [64 and 256 sources](MANY.md) and back to this preset |
| L | Cycle between 4, 16 and 1 local lights |
| F | Toggle height fog |
| S | Toggle all shadows |
| T | Exit or enter the spotlight preset |

## Application contract

The [light list](LAMPS.md) already accepts up to 16 sources. This extension
lets a caller select one important cone for occlusion. It reuses the pinned
Bloodshot pointFlux adaptation and the existing skinning dispatch and
directional filter. Bloodshot's ray tracer does not supply this raster
projection. There is no extra light selection policy or scene registry.

* Reserve a second tile at creation with `LitSurface.has_spot_shadow` in
  [native](../../backends/gfx-native/lit.blood) or `spotShadow:true` in
  [WebGPU](../../backends/gfx-web/lit.js). This requires the opaque
  material path with a normal texture. The default remains a single tile.
  The depth32float atlas is twice the tile width and must fit
  `maxTextureDimension2D`. At 512² the extra tile costs 1 MiB. The same
  depth texture binding and render pass cover both projections.
* After a successful `gfx.local_frame`, pass its output to
  [gfx.spot_frame](../../packages/gfx/surface.blood). For example, the
  [paint application](finish.blood) selects the first of four sources.

```blood
let size=gfx.spot_frame(mut output,local,gfx.SpotShadow {
    lamp:0,near:0.25,far:12.0,bias:0.023,debug:false
})
```

* A zero return leaves the destination unchanged. The zero-based lamp must
  be active and have an outer half-angle cosine in [0.05, 0.9999].
  Use 0.001 ≤ near < far ≤ 65504 and 0 ≤ bias < near in scene units.
  On success send the full 1,376 bytes to `LitPass.upload` or
  `target.submit`. The last 16 bytes hold near, far, axial receiver bias
  and debug. A regular local packet skips the second draw.
* Keep all needed casters in the submitted instances, including those
  outside the camera. The receiver tail only receives shadows. Changes to
  pose, projection, light, debug or materials require full submission.
  A retained camera redraw samples the previous atlas. Size changes keep
  the shadow resolution fixed. Close the pass before destroying the device.

The shader derives a square perspective frustum from the selected cone.
It subtracts the exact projected depth difference between the receiver
and a point one bias length closer along the axis. A 3×3 percentage-closer
filter reads only its own tile. Outside the projection, within two texels
of its border or too near for the bias it returns full visibility. Pick
tight clip planes and tune bias to limit acne and detached contact shadows.
The debug image shows visibility in the square projection, including
corners where the cone contributes no light. Only the chosen source's
linear contribution receives this factor, before fog, exposure and display
encoding. Omnidirectional shadows and translucent casters are unsupported.

## Reproduce and measure

Run `examples/rig-view/morph.sh --spot` from a committed checkout with the
[host prerequisites](MORPH.md#run). It installs and audits an isolated SDK,
builds the native and WASM applications and puts captures, CPU geometry,
reference masks and timing data in `target/rig-view/spot`.

The [independent reference](check_spot.py) intersects 8,580 segments per
pose from the light to a grid of visible floor samples against 4,148
CPU-deformed triangles. It excludes a central strip occupied by the actor.
At a 50% visibility cutoff the shadow intersection over union was 98.33%
(left), 98.21% (right) and 98.85% (right after scrubbing). Filtering and
receiver bias can shift edges. The [sampled reference mask](evidence/spot-rays-right.png)
marks excluded rays gray. These checks only cover the floor.
All nine native and Chromium captures
matched exactly in RGB8. Retained native redraws reproduced the captures.
Chromium reproduced the first frame after resize and device recreation,
then released all tracked buffers, textures and devices.

The [samples](evidence/spot.json) compare the same reserved atlas, pose and
lights with just the sun casting shadows and with both shadows. Chromium
recorded one extra indexed depth draw of 4,148 triangles. The local packet
sizes were 640, 784 and 1,360 bytes before selecting a cone. Both paths
share the same six material draws, receiver and compute skinning work.

| Local lights | Native sun ms | Native both ms | Browser sun ms | Browser both ms |
|---:|---:|---:|---:|---:|
| 1 | 242.29 | 253.68 | 180.70 | 210.20 |
| 4 | 424.94 | 363.36 | 337.30 | 336.90 |
| 16 | 337.23 | 410.43 | 509.85 | 559.55 |

These are medians of six updates per configuration after one warmup,
at 960×540 with two 512² tiles. Both hosts used SwiftShader software Vulkan.
Native measures encoder creation through blocking completion, alternating
pair order. Chromium measures the first packet write through queue
completion, toggling U off and on in sequence. Both exclude Blood
preparation and screenshot readback. Shared CPU load and browser
scheduling can dominate differences between configurations. The four-light
native median decreased with the extra draw and the 16-light native
control varied from 313 to 950 ms. These samples cannot establish GPU
stage costs or predict hardware frame rates.
