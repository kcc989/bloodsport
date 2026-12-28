# All-source lighting for opaque materials

| Shared list of 16 | All 256, native | All 256, Chromium |
|---|---|---|
| ![Bounded](evidence/full-bounded.png) | ![Native](evidence/full-native.png) | ![Browser](evidence/full-browser.png) |

Use this path when preserving individual highlights matters more than
the cost of shading every source. The [bounded](MANY.md) and
[per-range](RECEIVERS.md) paths remain available on the same pass.

## Try it

Follow the [paint build instructions](MATERIALS.md#try-it). Open
[the optional path](http://127.0.0.1:8765/?mesh=paint&shadow=512&many&exact)
or launch the native example.

```sh
RIG_FULL=1 RIG_PAINT=1 RIG_LOW=1 examples/rig-view/native.sh --window
```

In SDL press T then C to open the 64-light stage. Click to pause before
pressing **A** on either host. A toggles all lights and the previous
budget. **C** switches from 64 to 256 sources, then exits to the small
spotlight scene. Move to scrub, use arrow keys to pan and press F for fog.
U toggles the additional spotlight shadow. Without the opt-in the default
pass keeps the smaller layout and A is inactive. Software devices can
take seconds per update, especially at larger viewport sizes.

## SDK use

Enable `LitSurface.has_full_lights` in [native](../../backends/gfx-native/lit.blood)
or `fullLights: true` on [litTarget](../../backends/gfx-web/lit.js).
Use [gfx.full_frame](../../packages/gfx/surface.blood) with a successful
material frame and an array of zero through 256 `LocalLight` values.

```blood
let bytes=gfx.full_frame(mut out,materials,lights,air,shadow)
```

* Supply one `gfx.FullFrame` output slot. `air` and `shadow` are optional
  height fog and spotlight settings. See the [Blood application](finish.blood).
  Use the original source index for the shadow. Packing moves that cone
  to slot zero and preserves other source order. Enable the separate
  [spot tile](SPOT.md) on the adapter for this option.
* Zero bytes means rejection. Invalid sources, an out-of-range shadow,
  a point selected as a shadow cone or more than 256 lights leave the
  destination unchanged. Submit exactly the returned byte prefix to
  `LitPass.upload` or `target.submit`. Both hosts check packet sizes,
  light rows, device configuration and transfer budget before queue writes.
* A new pose, light, mask or fog setting needs a fresh packet and submission.
  Retained camera redraw reuses the previous pose, lighting and depth atlas.
  The additional uniform is pass-owned and survives canvas resize. Close
  the pass before replacing its device.

The [shader](../../backends/gfx-web/lit.wgsl) evaluates the first 16 rows
in the original material loop. The optional fragment entry continues over
every active suffix row using the same GGX or stepped response and the
pinned Bloodshot [pointFlux adaptation](LAMPS.md#attenuation-and-verification).
It sums linear radiance before applying height fog, exposure, tone mapping
and sRGB encoding once. The selected cone and sun each use their own
visibility. Other lights are unshadowed. The shader lights opaque surfaces
and the floor. The separate translucent strip pipeline stays unlit by these
sources and cannot be combined with this material packet.

These inverse-square lights have no finite distance cutoff. Trimming
distant lights in screen tiles can miss reflections. For this bounded
source count the entire suffix fits in one fragment uniform, so the
implementation needs no tile construction, intermediate HDR image or
additive blending. Cost grows with source count and shaded fragments.

## Resource contract

Call `gfx_native.missing_limit(limits, true)` or `checkFullLimits` on the device limits. The
ordinary [surface requirements](MATERIALS.md) still apply. This variant
also requires binding index 13 (at least 14 bindings per group), two
uniform buffers per shader stage and both maximum buffer size and uniform
binding size of at least 11,520 bytes. Failure is explicit. The host
does not automatically reduce the list.

The default 3,232-byte uniform remains. Opting in adds a 240 × 48-byte
uniform and one binding. Only the active suffix is written. The 12,896-byte
Blood record uses a 1,376-byte prefix plus 48 bytes per source beyond 16.
At one actor the example also streams 2,040 bytes for four receiver
vertices, 41 joint transforms and two morph coefficients. Nine indexed
draws cover two shadow views, six opaque material ranges and the floor.
Bypassing the spotlight shadow removes one draw.

## Verification and software cost

Run `examples/rig-view/morph.sh --full` from a committed checkout with the
[host prerequisites](MORPH.md#run). This installs and audits a fresh SDK,
builds the two targets, runs the [wide reference](check_many.py) and
exercises [native](native/lists.blood) and [Chromium](check_full.py) on the
[CC0 Knight](CHARACTER.md). See `target/rig-view/many` for all captures.

The reference expands its original uniform and evaluates all rows in a
single loop. It shares the lighting math, so the comparison checks
packing, indexing, ordering and compositing. The separate
[CPU floor test](lamp_reference.py) checks the lighting equations on
smaller lists. The full path matched both reference poses at 64 and 256
lights. Fog and shadow bypass combinations also matched across hosts at
64 lights. The tests check resize, device reconstruction, retained native
redraw, suffix rejection and release of the extra buffer.

| Sources | Light bytes | Total bytes | CPU packing µs | Native ms | Browser ms |
|---:|---:|---:|---:|---:|---:|
| 16 of 64 | 1,376 | 3,416 | — | 230.0 | 292.1 |
| All 64 | 3,680 | 5,720 | 2.38 | 323.5 | 658.0 |
| 16 of 256 | 1,376 | 3,416 | — | 291.0 | 285.1 |
| All 256 | 12,896 | 14,936 | 8.86 | 1403.9 | 2265.1 |

[Samples](evidence/full.json) are SwiftShader software Vulkan wall times at
512×288, with 512² shadow tiles. Full rows show medians of four measured
updates at tick 90 after warmup. Native CPU packing includes generating
the source layout, averaged over 100 calls per sample. Native rendering
runs from encoder creation to blocking completion. Chromium measures
from the first material write to submitted work completion. Both exclude
screenshot readback. The bounded controls are separate runs in the same
kit with five samples at each of two poses. An additional regression
test overlapped some bounded controls. Load on the shared machine
can vary. Use these measurements to estimate software cost only.
