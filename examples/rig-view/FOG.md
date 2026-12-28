# Height fog in the material pass

![Browser view with low blue mist and warm metal highlights](evidence/mist-ui.png)

[Uniform amber haze](evidence/haze.png) · [Native height fog](evidence/native-mist.png) · [Ten actors](evidence/mist-10.png)

The material adapter can integrate an exponential atmosphere along the ray
from the eye to each opaque surface. Fog is optional. The original
`material_frame` path keeps its fixed world-space edge fade. The new
`fog_frame` replaces that fade and supplies a matching background color.

## Try it

Follow the [material prerequisites and build steps](MATERIALS.md#try-it).
Open [the mist scene](http://127.0.0.1:8765/?mesh=paint&shadow=512&fog)
or launch `RIG_PAINT=1 RIG_LOW=1 examples/rig-view/native.sh --window`.
Use F for height fog and H for uniform haze. Press the active key again
to restore the previous material shader. Orbit, scrub, change the crowd
size or toggle shadows while inspecting the result. The demo uses the
[CC0 KayKit Knight](CHARACTER.md) and [six material ranges](MATERIALS.md).

## Application contract

Install `--package gfx --gfx-adapter lit --gfx-adapter native` with hosts. After a successful
`gfx.material_frame`, supply its one-element array and a caller-owned
one-element `gfx.FogFrame` array. For example, [finish.blood](finish.blood)
uses the following profile.

```blood
let air=gfx.HeightFog {
    density:0.48,falloff:1.3,base_y:0.1,start:1.2,
    color:[0.028,0.085,0.19]
}
let bytes=gfx.fog_frame(mut out,frame,air)
```

A zero result leaves the destination unchanged. On success submit the
592 bytes as the material constants in `LitPass.upload` or
`target.submit`. All eight material slots precede the 48-byte fog row.
Unused rows are zeroed. The six-range demo writes 144 additional bytes
per full update. The adapter retains the clear color for camera-only
redraws. Change the profile or exposure through a full submission.
There is no extra texture, binding, draw or render pass.

* Density is extinction per world unit at base_y. Moving up one unit
  multiplies it by exp(−falloff). Zero falloff gives homogeneous fog.
  The start distance skips the initial part of the ray. Density, falloff,
  start and linear RGB components must be finite and in [0, 65504].
  Base height may also be negative down to −65504.
* max_opacity defaults to 1 and must lie in [0, 1]. Zero density or
  opacity keeps surface radiance intact while retaining the selected sky.
  The sky uses the supplied in-scattering color at full strength.
* The shader adapts Bloodshot's
  [analyticFog](https://github.com/anomalyco/bloodshot/blob/9cd73ba4589f3d5d78c5d4eebfe2b875b3bdcc96/src/linux/trace/gpu/air.wgsl.inc)
  for a single segment, retaining its near-horizontal series and bounded
  exponential. The column integral gives optical depth τ. The shader
  mixes surface radiance and fog color at min(max_opacity, 1 − exp(−τ)),
  applies exposure and Reinhard mapping, then encodes sRGB once for the
  existing UNORM output. This includes emissive surfaces.
* In-scattering is constant. The shader omits directional scattering,
  shadowed volumes and multi-segment paths. The floor has a finite edge
  that may remain visible against the clear color. The effect applies to
  opaque material frames only.

## Verification

Run `examples/rig-view/morph.sh --paint` from a committed checkout. The
temporary project installs the SDK and builds Blood native and WASM. The
check writes captures, native.txt and fog-web.json under
`target/rig-view/paint-gpu-512`. For SDL input verification run the
[dedicated Xvfb check](README.md) with RIG_PAINT=1, RIG_KNIGHT=1 and
RIG_LOW=1. Use a private display for simulated input.

The six fogged views at 960×540 matched byte for byte in RGB on
wgpu-native and Chromium 156 with SwiftShader. Browser comparisons hide
the HTML labels to test the full compositor image. The test also compares
a 1,024-step CPU midpoint integral to 46 unlit floor pixels. The maximum
channel delta was zero. For an independent transfer check, 15,864 head
pixels matched the capped-opacity emission prediction of RGB (125, 75, 41)
within one level.

The SDL check passed on Xvfb with Mesa llvmpipe, including physical-key
event simulation for F and H, pass recreation, resize and exit. The browser
resized with fog active, rebuilt the device and reproduced the input image.
Tracked counts returned to seven buffers and six textures on rebuild and
zero on close. The native test also checks a retained draw and rejects
truncated profiles and invalid opacity.

[Raw measurements](evidence/fog.json) cover eight paired updates after
one warmup pair with one actor at tick 90 and a 512×512 shadow map.

| Host | Original fade median | Height fog median |
|---|---:|---:|
| Native | 128.48 ms | 136.24 ms |
| Browser | 154.30 ms | 103.85 ms |

Native timing starts before Blood preparation and ends at queue completion.
The browser timer starts at the material upload and ends when the submitted
work completes. Browser toggles are triggered by keyboard input and may
include prior queue work. Native pair order alternates and browser pairs
always start with fog. These short, noisy software runs measure whole frame
updates on a shared machine. They cannot isolate the shader cost or predict
hardware performance.
