# Choosing local lights for a receiver volume

| Four selected, Chromium | Sixteen selected, native | All 256, test shader |
|---|---|---|
| ![Four](evidence/many-four.png) | ![Sixteen](evidence/many-sixteen.png) | ![Full](evidence/many-full.png) |

Follow the [material setup](MATERIALS.md#try-it) and open
[the 64-source scene](http://127.0.0.1:8765/?mesh=paint&shadow=512&many).
In the SDL paint viewer press T then C. Press **L** for 16, 1 or 4 slots
and **C** to switch to 256 sources, the original spotlight preset and back
to 64. Move to orbit, click to scrub, pan with the arrows and press D to
inspect the selected key's shadow. At four slots the two large layouts
select the same sources. Use sixteen slots to see the added bank of lights.

Use [all-source lighting](FULL.md) if the omitted highlights matter.

Press **I** to test [separate lists per material range](RECEIVERS.md) on one actor.

## Use the selector

The [Blood selector](../../packages/gfx/surface.blood) takes a slice of
`LocalLight` values and a caller-defined world-space box. Use a box that
encloses all relevant receivers for this submission, including animated
extremes and the floor. The same function can run separately for different
views or objects. This example defaults to one list for all material ranges.

```blood
let chosen=[gfx.LightSelection {}]
let budget=gfx.LightBudget {low:[-9.0,-2.0,-9.0],high:[9.0,6.0,9.0],
    capacity:16,priority:.Some(key_index),minimum:0.002}
if !gfx.select_lights(mut chosen,source,budget) { return 0 }
let selected=[source[key_index];16]
for i in 0..chosen[0].count { selected[i]=source[chosen[0].indices[i]] }
gfx.local_frame(mut out,frame,selected[0..chosen[0].count],air)
```

* Capacity is 0–16. A priority index requires at least one slot and always
  goes first. To project that cone pass slot zero to
  [gfx.spot_frame](SPOT.md). Priority also works for an ordinary point.
  Without priority, omit the field and provide your own scratch initialization.
* Selection validates every light, including skipped entries, with the
  same checks as `local_frame`. Box coordinates must be ordered and in
  ±65504. The minimum must be finite and nonnegative. Failure returns
  false and leaves the destination unchanged. Zero capacity without a
  priority is valid and reports all omissions.
* Clamp the light position to the box. Let d be the distance from the
  source to this closest point. The maximum RGB intensity divided by
  `softening2 + d²` bounds each incoming channel of the adapted Bloodshot
  [pointFlux](LAMPS.md#attenuation-and-verification) within the box.
  Angular attenuation and visibility can only decrease it. An unsoftened
  source inside the box with positive power gets infinite score. Zero
  power always scores zero.
* Scores use float64. The remaining slots sort by descending score with
  source order breaking ties. Keep the source order stable across frames.
  `below` counts entries strictly below the minimum, `overflow` counts
  the remaining unselected entries and `omitted_flux` sums their bounds
  across both groups. This is a linear incident-light estimate subject to
  floating-point rounding. BRDF, exposure and tone mapping prevent treating
  it as a pixel error bound. No positive finite distance makes these lights
  exactly zero. Truncation is an explicit approximation.
* Cost is O(sources × capacity) with fixed scratch arrays, no retained
  state and no new GPU resource. Cache the result while inputs stay fixed.
  A changed list needs a fresh submission. A large box can overrate distant
  lights and rank changes can cause popping. The application decides whether
  to split the box, reserve a light, or change the budget.

## Image checks

Run `examples/rig-view/morph.sh --many` from a committed checkout using
the [host prerequisites](MORPH.md#run). This installs and audits the SDK,
builds Blood for native and WASM and writes captures and measurements to
`target/rig-view/many`. The [example](finish.blood) arranges warm and cool
points in rings around the [CC0 Knight](CHARACTER.md). The shadowed cone
is last in the source array. A second bank comes closer to the stage in
the larger layout. The receiver box stays fixed as the camera pans one
unit and the actor changes pose from tick 90 to tick 0.

The [test](check_many.py) independently sorts the packed source rows,
checks selected indices for both poses and compares all eight production
captures. Native and Chromium differed by at most one RGB8 level.
Chromium also resized, rebuilt the device, reproduced the scene and
released all tracked textures, buffers and devices.

A separate Chromium page expands only its test uniform from 3,232 to
13,696 bytes. It first reproduces the four-light control, then evaluates
every source with the same shader, shadow, material and display transform.
The reference places the key first and leaves other rows in author order.
Every image below is 512×288. Error is absolute RGB8 difference across
the entire frame, including the background. Paired values show the two
camera and pose settings.

| Sources | Budget | Below minimum | Over budget | Mean | 95th percentile | Peak |
|---:|---:|---:|---:|---:|---:|---:|
| 64 | 4 | 0 | 60 | 1.7027 / 1.6452 | 6 / 7 | 101 / 223 |
| 64 | 16 | 0 | 48 | 0.3262 / 0.3347 | 1 / 1 | 77 / 101 |
| 256 | 4 | 135 | 117 | 2.8629 / 2.8135 | 10 / 10 | 134 / 223 |
| 256 | 16 | 135 | 105 | 1.6457 / 1.7211 | 7 / 7 | 107 / 133 |

The largest differences are localized. A low average can conceal a
missing highlight. Both tested poses improved on average with 16 slots.

## Software timing

| Sources | Budget | Native preparation µs | Native render ms | Chromium render ms |
|---:|---:|---:|---:|---:|
| 64 | 4 | 2.52 | 109.99 | 133.25 |
| 64 | 16 | 3.10 | 199.32 | 224.90 |
| 64 | All, test only | — | — | 487.70 |
| 256 | 4 | 8.47 | 87.81 | 85.55 |
| 256 | 16 | 8.78 | 155.18 | 157.15 |
| 256 | All, test only | — | — | 2149.35 |

[Raw samples](evidence/many.json) use SwiftShader on a shared CPU with
512² sun and spotlight tiles. The native preparation column includes
building the fixture, ranking and packing the local frame, averaged over
100 calls per sample. Native rendering covers encoder creation through
blocking completion. Browser timing spans the first material write through
queue completion. The rendering columns exclude Blood preparation and
readback. Each median combines five measured updates after warmup at each
of the two poses. Native alternates budget order. Chromium cycles through
16, 1 and 4. The reference includes extra uniform writes and a different
shader layout. Run-to-run contention limits comparisons. These wall times
do not measure hardware GPU performance.
