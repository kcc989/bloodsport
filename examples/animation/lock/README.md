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

## Overlapping contacts on a rotating slope

![CesiumMan double support](CesiumMan-terrain.png)

![RiggedFigure double support](RiggedFigure-terrain.png)

The [second trial](terrain.blood.in) uses a 0.15 radian incline rotating at
0.7 rad/s around world Y and translating at 0.15 m/s. The application probes
each socket with a filtered Rapier ray and transports each acquired point
by its own rigid displacement. It rechecks the surface height and normal
every tick. Contact signals are explicit test windows on ticks 0–11 and
4–15, with four-tick smoothstep ramps and five ticks of full overlap.
The image shows tick 10. Rings mark the probed targets.

The caller calibrates each sole axis from world up at clip time zero,
uses a 60 mm ankle offset, and selects the larger weighted root drop
for outer reach with 3 mm headroom and a 300 mm cap. This moves the
visual root only. The release blends three local rotations back toward
each freshly sampled pose. The test checks every weight and exact socket
return at zero weight. Surface alignment constrains tilt, leaving twist
free. The test assumes continuous support under both probes. It does
not infer gait from motion, validate sole mesh clearance or model a
physical character balancing on the platform. The long double stance
deliberately conflicts with CesiumMan's swing and forces a large crouch.

Peak distances and unit-vector differences use full contact ticks only.
Drop covers the whole sequence. The same batch timing method applies.
Native and browser traces and geometry matched exactly.

| Rig | Raw mm | Solved µm | Axis difference | Root drop mm | Native µs | Browser µs | Changed pixels |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CesiumMan | 352.29 | 0.178 | 6.43e-7 | 143.30 | 16.90 | 47.75 | 17986 |
| RiggedFigure | 53.67 | 0.122 | 3.75e-7 | 14.06 | 22.94 | 23.75 | 4805 |

## Support loss and bounded reacquisition

![CesiumMan after changing decks](CesiumMan-transfer.png)

![RiggedFigure after changing decks](RiggedFigure-transfer.png)

The transfer pair of runs keeps both signals on for zero-based ticks 0–15.
At tick 5 the application removes the rotating deck. The filtered rays
miss on ticks 5 and 6. A new flat deck at −140 mm moving at (−0.22, 0,
−0.25) m/s appears at tick 7. The app supplies distinct generation tokens
to `support_fade`. The old target stays frozen through release. Weight
reaches zero on tick 8 and acquisition from the newly sampled sockets
starts on tick 9. Both feet reach full weight on tick 12 and start
releasing again on tick 16. Bars show the common weight and root drop.
Only one support is active at a time in this trial.

The actor stays at its original elevation. `limited_drop` caps the visual
offset at 40 mm with a speed limit of 0.6 m/s. The browser checks every
weight and root step. The lower surface is intentionally unreachable.
For each fully weighted leg the Blood fixture checks the solved socket
error against the distance beyond the sum of the two link lengths within
10 µm. Applications can use this residual to reject an implausible
contact or request a change to the actor's motion.

| Rig | Raw peak mm | Remaining mm | Max axis difference | Changed pixels |
| --- | ---: | ---: | ---: | ---: |
| CesiumMan | 477.27 | 196.92 | 2.80e-7 | 13407 |
| RiggedFigure | 157.24 | 99.66 | 3.02e-7 | 8107 |

## Simultaneous contacts on separate decks

![CesiumMan with separate supports](CesiumMan-split.png)

![RiggedFigure with separate supports](RiggedFigure-split.png)

The final trial places one moving box under each initial socket. The
surfaces are 30 mm above and 110 mm below zero. They move at +0.2 and
−0.3 m/s along X for CesiumMan and Z for RiggedFigure. The application
checks each ray's body identity and compares every carried anchor to the
expected displacement within 10 µm. Both anchors stay active together
through tick 18. The fixture asserts zero Blood heap allocations during
pose sampling and correction, excluding world creation and stepping.

The A and B labels mark the start of each priority window. Until tick 8
the right foot has priority for the shared visual root. The left takes
priority thereafter. Both limbs keep their own fade weights. The helper
`requested_drop` ignores zero-weight requests, mixes ties at the highest
priority and fades partial influence. `limited_drop` then enforces the
same 40 mm and 0.6 m/s bounds. The high residuals below are measured
unreachable goals. This test does not move the physical controller.

| Rig | Raw peak mm | Remaining mm | Changed pixels | Native vs WASM max difference |
| --- | ---: | ---: | ---: | ---: |
| CesiumMan | 485.27 | 205.30 | 12991 | 0 |
| RiggedFigure | 148.49 | 108.26 | 9847 | 0 |

## Attribution

[CesiumMan](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/CesiumMan)
and [RiggedFigure](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/RiggedFigure)
© 2017 Cesium, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The captures adapt poses, heading, leg rotations and material for comparison.
