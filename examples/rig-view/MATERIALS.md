# Surface materials

See [local lights](LAMPS.md) for caller-selected point and spot lighting.

See [height fog](FOG.md) for an optional camera-relative atmosphere.

![A paused pose in Chromium with directional shadows and tangent-space detail](evidence/material-web.png)

[Head override at the same pose](evidence/material-override.png) · [50 instances in SDL](evidence/material-window.png)

The [CC0 Knight](CHARACTER.md) ships with one atlas. This example gives its six
skinned parts four finishes in [Blood](finish.blood). It reuses the [surface
frame fixture](FRAMES.md), including its generated tangent axes and reflected
inverse binds. The example generates a 64×64 dimple pattern and
derives two 256×256 companion maps from the atlas pigments. The source
artist supplied the base color. The other channels are demonstration data. These
directions demonstrate the frame transform and are independent of an authored
MikkTSpace bake. No material import or asset conversion service is needed.

## Try it

Use the [rig prerequisites](MORPH.md#run). From a committed checkout run
`examples/rig-view/morph.sh --paint` to build, audit, install and exercise the
SDK in a temporary project. Select `--package gfx --gfx-adapter lit --gfx-adapter native` when
installing with hosts. The example also depends on assets and animation.

For interactive use from this repository run

```sh
examples/rig-view/build.sh
python3 examples/rig-view/knight.py --paint
RIG_PAINT=1 RIG_LOW=1 examples/rig-view/native.sh --window
python3 -m http.server 8765 --bind 127.0.0.1 --directory target/rig-view/web
```

Open [Materials](http://127.0.0.1:8765/?mesh=paint&shadow=512). Move to orbit,
click to pause and move to scrub. Arrow keys pan and Home resets the pan.
N disables normal detail, M switches only the head to stepped diffuse and S
toggles shadows. With the original head finish, B, G and E independently
bypass base color, metallic-roughness and emission textures on the head.
Q isolates emission for a transfer test. R destroys the current device and starts another session.
The browser resets controls while the native window preserves the pose.
This exercises deliberate replacement. Recovery from unexpected driver loss
has not been verified.

## Use the API

1. Supply the [surface frame buffers](FRAMES.md) to `LitPass.open` in
   `backends/gfx-native/lit.blood` or `litTarget` in `backends/gfx-web/lit.js`.
   Set frames, one sRGB RGBA8 atlas and one linear RGBA8 normal map.
   See [rig.blood](native/rig.blood) and [app.js](app.js) for both host contracts.
   Open a new pass, or use a new cache revision, when changing immutable data. All maps use the
   same sampler. For a flat normal use a one-pixel map and zero normal scale.
2. Populate one [gfx.MaterialFrame](../../packages/gfx/surface.blood) with
   `gfx.material_frame` using your LitView, SunLight and one to eight
   MaterialRange records. Each count must be a positive multiple of three. The ranges must cover the caster stream exactly,
   excluding receivers. The maximum is 16,777,216 indices so every exclusive
   end fits in an f32. Invalid input returns zero and leaves the packet intact.
3. Pass only the returned byte count to `LitPass.upload` or `target.submit`.
   All instances share the same ranges. The color pass uses one indexed
   instanced draw per part plus the optional receiver. The shadow pass uses one
   caster draw. Changing a finish updates the packet without rebuilding meshes.
4. Resize with `LitPass.resize` or a new nonzero submit size. Release the target
   with `LitPass.close` or `target.close()`, evict cached assets after the last
   lease and destroy the device. Recreate targets and caches per device.

[lit.wgsl](../../backends/gfx-web/lit.wgsl) uses Bloodshot's Smith masking and
GGX density with Schlick Fresnel, a minimum effective roughness of 0.05 and
a Lambertian diffuse term. Bands 2–8 replace the direct BRDF with quantized
diffuse. Normal detail follows the morphed and skinned tangent and handedness.
A 3×3 depth comparison attenuates direct light. Receiver bias varies with the
geometric normal and shadow resolution. Ambient and emission stay unshadowed.
Lighting uses linear RGB, followed by exposure, x/(1+x), distance haze and
one sRGB encode into an unorm target. This is an opaque directional model
with constant ambient light. It omits environment reflections and transmission.

## Texture set and limits

The application owns the RGBA8 data through creation. Supply one set per
target. Each range chooses maps independently without changes to the bind
group. A disabled map leaves its constant factor in place. With the shared
atlas UVs and sampler, all instances use the same range assignments.

| Input | Native field | Web option | Sampling and factor |
| --- | --- | --- | --- |
| Base color | LitStyle.atlas with format .Srgb8 | atlas with rgba8unorm-srgb | sRGB RGB × linear tint |
| Tangent normal | LitSurface.normal | normal | linear XYZ scaled by normal_scale in XY |
| Packed ORM | LitSurface.metallic_roughness | metallicRoughness | linear R occlusion, G × roughness and B × metallic |
| Emission | LitSurface.emissive | emissive | sRGB RGB × linear emission |

Native optional maps are `LitMap {width,height,texels}`. Browser maps take
`{rgba,width,height,format}` with Uint8Array pixels. Omit either of the last
two maps to upload a white 1×1 neutral texel. The last two channels follow the
glTF convention. Default opaque draws ignore alpha.
Set `base_map`, `metallic_roughness_map` or `emissive_map` false per
SurfaceMaterial to bypass the corresponding factors’ texture modulation. The three disabled flags occupy bits 4–6
of the numeric style field after the low four band bits. The ABI remains
48 bytes per range.

Set `SurfaceMaterial.occlusion_strength` in [0, 1] to attenuate only the
constant ambient term by `1 + strength * (R - 1)`. Sun, local lights and
emission are unaffected. A zero default preserves older packets. This
control is independent of `metallic_roughness_map`, so packed red can
still be sampled when metallic and roughness use constants. There is
no extra texture or UV binding. Pack separate AO maps offline if needed.

Style bit 7 stays reserved. Bits 8–15 store strength rounded to the nearest
UNORM8 step. The largest strength error is approximately 0.001961.
Older hosts reject nonzero strength, so ship the updated lit adapter
and shader together. See the [glTF sample](../assets/README.md#shading-imported-material-ranges).

The SDK lit adapter ships `backends/gfx-web/lit.wgsl` beside its JS module.
Use `await litShader()` for module-relative loading or supply WGSL directly.
A native application reads the same file and gives its text to `LitPass.open`.
Check `checkSurfaceLimits(device.limits)` in JS or
`gfx_native.missing_limit(device.limits())` in Blood. JS throws
a RangeError for insufficient limits and Blood returns the name of the limit.
The forward pass uses five sampled textures including depth, one sampler,
and binding indices through 12. The compute pass needs five storage buffers
and 64 invocations per workgroup. The uniform binding occupies 3,232 bytes.
Neither host requests an optional GPU feature for this path. Both software
devices reported limits of 16 sampled textures, 1,000 bindings and eight
storage buffers per stage.

## Evidence

```sh
RIG_PAINT=1 RIG_LOW=1 examples/rig-view/native.sh
python3 examples/rig-view/check_web.py --paint --low --compare
RIG_PAINT=1 RIG_LOW=1 examples/rig-view/native.sh --bench
```

Chromium 156 and wgpu-native 29 on SwiftShader agreed within one RGB level
in the scene crops for six camera, pose, crowd and shadow states plus six
channel and finish overrides. Browser instrumentation counted seven buffers and six textures
before and after resize and device replacement, then zero after shutdown.
The emission check requires over 14,000 pixels near RGB (117, 62, 32)
from an sRGB (128, 64, 32) texel after decoding, tone mapping and encoding.
The browser also checks fallback upload size, format rejection, missing
limits, invalid shader responses and line diagnostics for malformed WGSL.
The SDL/X11 test used llvmpipe on a dedicated Xvfb display and checked
input, identical paused pixels after rebuilding, crowd culling and resize.

Initial upload was 5,334,744 bytes. Each frame uploads 448 bytes of parameters,
64 bytes of receiver vertices and 1,976 bytes per visible instance for
41 joints and two weights. [Timing and upstream sources](reuse.json) cover
software rendering only. Hardware performance remains unmeasured.


## Directional cutouts

Enable `LitSurface.has_cutouts` on native or `cutouts:true` on the web
when opening a directional surface target. Use the normal frame and sRGB
base atlas inputs. Both hosts require this option for the cutout packet.
The original opaque target and its packet sizes stay unchanged.

1. Build a valid `gfx.material_frame`. Wrap it with
   `gfx.cutout_frame(mut out,materials,tests)` and one `gfx.AlphaTest`
   per material range. The wrapper returns zero on invalid inputs and
   leaves the previous output intact. Success returns 608 bytes, the
   544-byte material layout tagged 3.5 followed by eight float32 factors
   and eight float32 cutoffs. Unused slots are cleared.
2. Set factor in [0,1] and a finite nonnegative cutoff. Both passes keep
   a fragment when `factor * sampledAlpha >= cutoff`. Alpha is straight
   linear coverage. Disabling `base_map` uses one for sampled alpha.
   A zero cutoff keeps every fragment. A cutoff above one rejects all.
3. Submit the packet through the normal lit API. The depth-only shadow
   pass now draws once per material range and samples the same texture,
   UVs, sampler and explicit level zero as the camera pass. Allow for
   extra fragment work and shadow draw calls.

### Adding a spotlight to cutouts

Enable both `LitSurface.has_cutouts` and `has_spot_shadow` on native or `cutouts` and
`spotShadow` on web at target creation. Existing one-tile targets reject
spotlight packets. Finish outstanding work, close the target with
`LitPass.close` or `target.close()` and reopen with the second tile enabled.
Retain the CPU atlas and geometry or a valid device cache lease through
migration. The depth texture width doubles, so allow twice the chosen
shadow size within the device limit. Each light draws once per range.

Call `gfx.spot_cutout_frame(mut output,cutouts,lights,shadow)` with a
successful directional cutout frame, up to 16 ordered local lights and
a `gfx.SpotShadow` selecting one cone. The 1,440-byte packet uses the
spotlight layout tagged 7.5 followed by eight factors and eight cutoffs.
Include the extra 832 bytes over a directional packet in the transfer
budget. Reuse the dual target for the original 608-byte directional
packet whenever the spotlight is unnecessary. The original one-tile
path and the ordinary opaque spot pass keep their existing layouts.

Cutouts have no fog, grouped or extended light lists, blending or vertex
alpha. See the
[CC0 glTF test](../assets/README.md#directional-alpha-cutouts).
