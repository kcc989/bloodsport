# Local lights by material range

| One list, Chromium | Three lists, native | Full reference, Chromium |
|---|---|---|
| ![Shared](evidence/receivers-global.png) | ![Per range](evidence/receivers-split.png) | ![All lights](evidence/receivers-all.png) |

The 256-source scene above uses 16 slots per shaded fragment in both
production captures. Look at the helmet and arms. Some small reflections
are missing even with separate lists.

Use the [large scene setup](MANY.md), press C for 256 sources, then L
for 16 slots. **I** toggles between one list and separate lists for the
floor, torso and head, and limbs. C returns to a shared list when switching
scenes. This example uses one actor's motion envelope, so selecting a
crowd falls back to the shared list. Click and move to scrub, use arrows
to pan and press D to compare the shared spotlight mask.

## Application contract

1. Supply one world-space receiver box per list. The [example](finish.blood)
   uses the floor rectangle, an envelope for material slots 2 and 3 and
   another for slots 0, 1, 4 and 5. The [native check](native/lists.blood) verifies
   all 12,444 indexed positions against the envelopes at each of 120
   sampled phases using the CPU pose and morph reference. Continuous
   interpolation or additional transforms require bounds for that motion.
2. Call [gfx.select_lights](../../packages/gfx/surface.blood) for each box.
   The caller controls each capacity from zero to sixteen and any minimum
   flux. Reserve the same priority source in every list to share its
   spotlight. Build each list with `gfx.local_frame`.
3. Put the default frame first. Supply one or two additional frames and
   one bit mask per override. Bit i selects material range i in the default
   frame, with zero-based indices. Masks must be nonempty, in range and
   disjoint. Each override contributes just its local lights. All instances
   in the same range share the same selection. Unmatched ranges and the
   receiver tail use the default list.

```blood
let shadow=gfx.SpotShadow {lamp:0,near:0.25,far:12.0,bias:0.023}
let bytes=gfx.receiver_frame(mut out,packets,[12,51],.Some(shadow))
```

4. Pass `.None` to omit the local shadow. With a shadow, the same light
   must occupy its specified slot in all lists. The default frame supplies
   the sun, fog, camera and material data. A zero return indicates failure
   and preserves the output. Submit the returned byte count to the existing
   native or browser lit adapter. Use a fresh submission after changing
   any list or mask. A retained camera redraw keeps the previous assignment.

### Optional retention

Use `gfx.select_lights_stable(mut out,source,budget,previous,retention)`
for boxes or sources that move. Supply the previous **active prefix** of
source indices for that group. Clear history when source identities or
order change. An index outside the current slice fails validation.
The application owns history and decides when to replace it.

Retention in [0,1] multiplies the ranking score for previous members by
one plus retention. A value of 0.1 gives incumbents a 10% advantage.
Ties still use source order. Priority, minimum eligibility and omitted
flux use the original inputs. The Blood test keeps an incumbent through
12 alternating ±6.25% challenges and replaces it at +25%. The example's
fixed envelopes and stationary rig lights need no history.

## What changed in the images

Run `examples/rig-view/morph.sh --many` from a committed checkout with
the [host prerequisites](MORPH.md#run). The [check](check_many.py)
independently ranks every list, compares native and Chromium images,
and renders every light in a wider test-only Chromium shader.
All 16 production pairs agreed within one RGB8 level. The spotlight
visibility image stayed identical when switching lists. The probe also
covers fog with and without the spotlight, resize, device recreation and
resource cleanup.

Each row compares one shared list with three range lists at equal per-pixel
capacity. Pose A uses tick 90. Pose B moves the camera one unit and uses
tick 0. Mean absolute RGB8 error includes the background. The count column
counts pixels with any channel more than 40 levels from the reference.
Peak is the largest absolute channel error. Arrows show shared → grouped.

| Sources | Slots | Pose | Mean | Pixels over 40 | Peak |
|---:|---:|:---:|---:|---:|---:|
| 64 | 4 | A | 1.7027 → 1.871 | 201 → 253 | 101 → 171 |
| 64 | 4 | B | 1.6452 → 1.7961 | 170 → 184 | 223 → 143 |
| 64 | 16 | A | 0.3262 → 0.1308 | 20 → 8 | 77 → 47 |
| 64 | 16 | B | 0.3347 → 0.1344 | 21 → 8 | 101 → 46 |
| 256 | 4 | A | 2.8629 → 3.0312 | 315 → 357 | 134 → 171 |
| 256 | 4 | B | 2.8135 → 2.9644 | 262 → 261 | 223 → 143 |
| 256 | 16 | A | 1.6457 → 1.1941 | 168 → 82 | 107 → 133 |
| 256 | 16 | B | 1.7211 → 1.2114 | 146 → 74 | 133 → 105 |

**Use the shared list for the four-slot fixture.** Separate boxes raised
average error in all four cases. At 16 slots, separate boxes more than
halved the count of large errors in the first 256-light pose and nearly
halved it in the second. A single highlight in pose A still got worse.
The ranking bounds incoming illumination and cannot predict the
view-dependent specular response. If missing an individual glint or
preserving exact light continuity is unacceptable, evaluate all relevant
sources. The [optional full path](FULL.md) evaluates up to 256 local lights.
The default and grouped paths retain their 16-source per-fragment limit.

## Cost

The grouped packet is 2,944 bytes versus 1,376 for the shared spotlight
packet, an increase of 1,568 bytes per full update. Both fit the same
3,232-byte uniform. The added space holds the masks, counts and two
16-row lists. There are no additional GPU allocations, bindings or draws.
Chromium recorded nine indexed draws with both shadows enabled, including
six material ranges, one floor and two depth draws. The fixture uses the
same skinning dispatch and two 512² shadow tiles in both cases.

| Sources | Slots | Native preparation µs | Native render ms | Browser render ms |
|---:|---:|---:|---:|---:|
| 64 | 4 | 3.51 → 8.48 | 93.38 → 164.96 | 208.95 → 215.20 |
| 64 | 16 | 3.39 → 7.17 | 226.21 → 211.49 | 490.75 → 386.60 |
| 256 | 4 | 10.72 → 17.41 | 130.05 → 112.46 | 151.10 → 177.70 |
| 256 | 16 | 12.44 → 22.18 | 249.15 → 216.50 | 302.85 → 291.80 |

[Raw results](evidence/receivers.json) are software Vulkan measurements
on SwiftShader at 512×288. Each median combines five measured updates per
pose after warmup. Native preparation averages 100 calls per sample. It
includes generating source rows, ranking and packing the light lists.
Grouped preparation also assembles the spot packet. The shared path
times `rig_lamps` alone, excluding the final spot wrapper. Native rendering
runs from encoder creation to blocking completion. Browser timing covers
the first packet write through queue completion. These wall times exclude
screenshot readback. A separate browser regression ran during sampling.
Shared machine load and scheduling can dominate
differences. No hardware GPU was measured.
