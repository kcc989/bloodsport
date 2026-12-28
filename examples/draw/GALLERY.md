# Bloodsport graphics gallery

Start with **Helios** to combine shader passes or **Survey crew** to animate
indexed geometry. Both run with original assets. The application chooses when
to update, submit and release resources. Select a title for controls and code.

| Command passes | Lit meshes |
| --- | --- |
| [**Helios**](field/HELIOS.md) · Pick a planet, step the particles and change bloom. | [**Survey crew**](../rig-view/README.md#run) · Scrub the pose, toggle shadows and switch between 1, 10 and 50 robots. |
| ![An outlined ringed planet and glowing particles](field/evidence/helios-0.png) | ![Survey robot in a paused pose](../rig-view/evidence/right.png) |
| [**Pond**](field/POND.md) · Select a fish and move it behind a lily pad to check visible edges. | [**Spotlight**](../rig-view/SPOT.md) · Move the cone and inspect the filtered depth mask. |
| ![A koi selected under lily pads](field/evidence/pond-640-0.png) | ![Warm spotlight and blue fill on a running Knight](../rig-view/evidence/spot-controls.png) |
| [**Transit**](field/TRANSIT.md) · Compare motion history with and without depth rejection. | [**Moving crowd**](../rig-view/MOVING.md) · Advance the clip and compare shared and separate poses. |
| ![Tram at sunset with accumulated samples](field/evidence/transit-2-1-7.png) | ![Animated grid of Knights](../rig-view/evidence/moving.png) |

The Knight examples need the pinned [CC0 KayKit asset](../rig-view/CHARACTER.md).
They have separate preparation steps. See [all command examples](field/README.md)
or [mesh and material options](../rig-view/README.md) for more.

## Run the two starting scenes

On Linux x86-64 use Blood 0.0.25, Clang and LLD 19, Python 3 and an absolute
`WGPU_HOME` for [wgpu-native 29.0.1.1](README.md#native-offscreen-check).
The automated browser checks use Python Playwright, NumPy, Pillow and
Chromium at /usr/bin/chromium. Run from the repository root.

| Scene | Checkout build and native capture | Selective install |
| --- | --- | --- |
| Helios | `examples/draw/field/build.sh && examples/draw/field/native.sh --helios` | [gfx with commands and shaders](field/HELIOS.md#reproduce-with-the-source-kit) |
| Survey crew | `examples/rig-view/build.sh && examples/rig-view/native.sh` | [gfx with lit, animation and assets](../rig-view/README.md#reproduce-from-an-installed-source-kit) |

For an interactive WebGPU session, serve the matching output directory.
Use a separate terminal for each server.

```sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory target/field/web
python3 -m http.server 8766 --bind 127.0.0.1 --directory target/rig-view/web
```

Open [Helios](http://127.0.0.1:8765/helios.html) or
[Survey crew](http://127.0.0.1:8766/). A CPU skinning option in Survey
crew still requires a graphics device. Helios requires WebGPU compute
and a mixed HDR, ID and depth render pass.

## Verification and limits

At SDK revision `33ec5fd` all ten gfx adapter choices passed individual
installation and audit. The commands and shaders install contained
all 19 public gfx WGSL files. The staged browser files matched them byte
for byte. The separate lit build used its own shader and loader. Both
installs passed the archive audit before and after use.

* Helios passed 66 Blood tests and 11 native versus visible Chromium RGB
  comparisons with zero differing pixels on SwiftShader. The test also
  destroys a device and checks reload. Its [timings](field/HELIOS.md#installed-kit-measurements)
  measure queue completion on the host.
* Survey crew passed 159 Blood tests and six comparisons within one RGB
  level. See [pass timestamps](../rig-view/README.md#software-timestamp-check)
  and the [50/200 character hardware recipe](../rig-view/CROWD.md).
* Physical GPU timing, display latency and on-device Apple Silicon rendering
  remain unverified. The headless crowd profiler cross-linked for arm64 macOS.
  The Linux command gallery has no tested native Metal build.
