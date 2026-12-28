# Foot socket on a moving deck

![CesiumMan blend and corrected right leg](CesiumMan.png)

![RiggedFigure blend and corrected right leg](RiggedFigure.png)

The amber ring projects the deck target in both panels. The left mesh uses
the uncorrected directional blend and the right mesh uses the solved
palette. Each screenshot shows the final tick. Labels report peak
socket-to-target distance over all 20 ticks.

## Reproduce

Run `examples/animation/lock.sh` on Linux. Use Blood 0.0.25, Cargo with
the locked Rapier dependencies cached and the wasm32-unknown-unknown
target installed, Python 3, Pillow 12.1+, Playwright and Chromium at
`/usr/bin/chromium`. Supply the pinned CesiumMan.glb and RiggedFigure.glb
under `target/assets`. The script checks their [hashes](../../assets/rigs/samples.sha256),
builds offline and serves a temporary loopback site for the browser.
Captures go to `target/animation-lock`. No original model is distributed here.

[The Blood application](trace.blood.in) advances separate Rapier worlds
using the same tick code in native and WASM builds. Each trial uses one
20-tick right-foot stance at 60 Hz. A dynamic deck translates laterally at
0.25 m/s. Ground probes select the support, and the caller advances its
anchor by the finite support displacement. The application uses
`character.advance` with a 0.28 m/s authored travel component plus the
clip's forward hip delta. Relative progress drives clip time. Extracted
travel is removed from the local hip to avoid counting it twice.

Four heading variants rotate the same authored clip about its parent
frame's up axis. Each variant derives from that single motion capture.
The changing heading crosses the circular blend seam. The application
chooses an ankle-relative offset, a 4 cm initial bend allowance, a pole
and a contact duration. It measures both the unconstrained socket and
the corrected socket against the same point on the support. Only this
point is constrained. The offset is a test attachment. Neither full sole
contact nor automatic stance detection is implied.

## Observations

One Linux run with Chromium 156 and SwiftShader produced the following
peak errors in metres. Offset error is the change in the world-space
socket offset vector from its animated value during correction. The
numbers measure numerical residuals for these reachable goals.

| Rig | Uncorrected | Corrected | Link length | Offset |
| --- | ---: | ---: | ---: | ---: |
| CesiumMan | 0.29737 | 1.95e-7 | 1.20e-7 | 3.46e-8 |
| RiggedFigure | 0.10699 | 1.43e-7 | 8.95e-8 | 3.39e-8 |

[Native](check.py) and [browser](compare.js) traces, final vertex data
and triangle indices matched exactly in this run. At 512 × 512 pixels,
the two poses differed by more than 16 channel levels at 4,465 and 3,109
pixels respectively. The captures use CPU-skinned vertices and WebGPU
indexed rendering with a shared solid test color.

Median microseconds per simulation and pose tick across seven batches of
400 ticks were 16.23 native and 64.25 browser for CesiumMan, and 14.85
native and 52.50 browser for RiggedFigure. Batches include one GLB import
and 20 world creations, each amortized across its ticks. The timed path
skips vertex packing, drawing, screenshots and display. No hardware GPU
or end-to-end frame rate estimate follows from this test.

## Attribution

[CesiumMan](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/CesiumMan)
and [RiggedFigure](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/RiggedFigure)
© 2017 Cesium, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The captures adapt poses, heading, leg rotations and material for comparison.
