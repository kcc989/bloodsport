# Point and spot lights for opaque materials

![The sixteen-light setting in Chromium](evidence/lamps-ui.png)

| Warm spot | Four lights | Four lights with height fog |
|---|---|---|
| ![One light](evidence/lamps-1.png) | ![Four lights](evidence/lamps-4.png) | ![Atmosphere](evidence/lamps-mist.png) |

For a single pass over up to 256 lights see [all-source lighting](FULL.md).

To prioritize sources within a fixed budget, see [light selection](MANY.md).

For a cone that casts shadows alongside the sun, see [spotlight shadows](SPOT.md).

## Try it

Use the [material build and local server instructions](MATERIALS.md#try-it).
Open [the four-light setup](http://127.0.0.1:8765/?mesh=paint&shadow=512&lamps)
or start the SDL viewer with
`RIG_PAINT=1 RIG_LOW=1 examples/rig-view/native.sh --window`. Press L to
cycle from the original sun to 0, 1, 4, 8 and 16 local lights, then back
to the sun. F toggles low blue mist. Click to pause, move to scrub and
press M to compare the metallic and stepped head finishes.

The [CC0 Knight](CHARACTER.md) uses the same animated pose, original atlas,
six material ranges and [generated companion maps](MATERIALS.md) in all
comparisons. The local presets set solar irradiance to zero and retain a
dim blue ambient. A warm cone from above left is followed by three fill and
rim lights. Alternating warm and cool points near the floor complete the
ring. The example owns these choices in [finish.blood](finish.blood).

## Adapter contract

The basic studio shader has one artistic point light. The separate material
pass now accepts a caller-selected array. Install the gfx package with the
lit adapter. After packing a valid `gfx.MaterialFrame`, provide one
`gfx.LocalFrame` output slot, the material source slice and up to 16 lights.

```blood
let key=gfx.LocalLight {
    position:[-1.4,2.8,1.5],direction:[0.3,-1.0,-0.5],
    intensity:[29.0,9.5,2.2],softening2:0.16,inner_cos:0.90,outer_cos:0.76
}
let fill=gfx.LocalLight {
    position:[1.55,1.6,0.4],intensity:[0.6,5.2,13.0],softening2:0.25
}
let bytes=gfx.local_frame(mut out,frame,[key,fill],.None)
```

* Supply world positions and outgoing directions. The adapter normalizes
  directions. Intensity is linear RGB. A point uses the default outer cosine
  of −1. For a cone use 0 ≤ outer_cos < inner_cos ≤ 1. These are cosines of
  half angles. Nonfinite inputs, zero directions, negative intensity and
  invalid counts or profiles are rejected. Positions are bounded to ±65504,
  intensity and squared softening to [0, 65504].
* Zero return means failure and leaves the output intact. On success pass
  exactly the returned prefix of the packet to `lit_upload_morph` or
  `target.submit`. Each light adds 48 bytes to a fixed 592-byte prefix.
  The light count occupies the third component of the shadow parameters.
  Entries follow the reserved atmosphere row in the existing View uniform.
  The original material and fog packets remain supported.
* Use `.Some(profile)` for [height fog](FOG.md). The shader adds local
  irradiance to ambient, emissive and directional contributions before
  fog, exposure, Reinhard mapping and sRGB encoding. Each local uses the
  selected GGX or stepped diffuse response with the same normal and material
  maps. The existing directional shadow only attenuates the sun.
* A changed list requires full submission. Camera-only redraw keeps the
  previous list. The adapter owns no scene registry or light history.
  It evaluates the active prefix at each shaded fragment. There is no
  automatic culling, clustering, range cutoff or IES
  texture. Larger scenes should choose relevant lights before submission.
  The light list needs no additional GPU allocation, bind group or pass.
  The interactive paint viewer reserves the optional second depth tile for T.

## Attenuation and verification

The packet adapts Bloodshot's [PointLight3D](https://github.com/anomalyco/bloodshot/blob/9cd73ba4589f3d5d78c5d4eebfe2b875b3bdcc96/src/geometry/mesh/point3d.blood).
The shader uses [pointFlux](https://github.com/anomalyco/bloodshot/blob/9cd73ba4589f3d5d78c5d4eebfe2b875b3bdcc96/src/linux/trace/gpu/light.wgsl.inc)
without photometric maps. Multiply intensity by the cubic smoothstep of
the outward ray cosine between outer and inner limits, then divide by
softening2 + squared distance. Points use a cone factor of one. At squared
distance ≤ 1e−12 the shader skips the undefined incident direction.

Run `examples/rig-view/morph.sh --paint` from a committed checkout. It
installs and audits the SDK, builds both targets and drives Chromium.
Captures and timing files are in `target/rig-view/paint-gpu-512`. The
[float64 reference](lamp_reference.py) intersects camera rays with the floor,
computes independent direct lighting, evaluates the BRDF and checks the
display conversion. It covers 190 rays outside the cone, 243 in the soft
edge and 77 inside, for the ambient, one-light and four-light presets.

## Software measurements

The [raw samples](evidence/lamps.json) cover one paused actor at 960×540
with a 512×512 sun shadow pass. Each row is the median of five updates
after a warmup per setting. The native run rotates the order. The browser
cycles through the counts with L. The material packet fits inside the
existing 3,232-byte uniform binding.

| Lights | Material bytes | Native ms | Browser ms |
|---:|---:|---:|---:|
| 0 | 592 | 115.7 | 132.3 |
| 1 | 640 | 142.2 | 177.7 |
| 4 | 784 | 237.7 | 244.1 |
| 8 | 976 | 294.2 | 384.1 |
| 16 | 1,360 | 468.1 | 560.6 |

Native timing includes Blood preparation through queue completion. Browser
timing covers the first material write through submitted work completion
and can include earlier queue work. The browser probe also requests a
subsequent retained camera redraw. Neither number includes screenshot
readback. These short SwiftShader software Vulkan measurements on a shared
machine show increasing costs with more active lights. They cannot isolate
shader time or predict hardware performance.

The six full-frame RGB comparisons between wgpu-native and Chromium 156,
including the four-light fog case, differed by at most one level. The
independent reference stayed within one level across 1,530 color samples.
The browser resized with fog and lights active, rebuilt the device and
reproduced the same scene. Tracked buffers and textures returned to zero
on close. The SDL test also exercised L on a dedicated Xvfb display with
Mesa llvmpipe, followed by reset, pass recreation, resize and exit.
