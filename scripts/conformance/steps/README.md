# Footwork

![A reversed stride in the external Chromium client](footwork.png)

Compare an abrupt clip switch, a crossfade that can be interrupted, and two
ways of correcting the same blended pose. The application owns the input
tape, 60 Hz clock, one dynamic ball, a moving deck, contact policy and
render loop. No scene registry, controller or world package is installed.

## Run outside the checkout

Use the [Linux prerequisites](../../../docs/VALIDATION.md#reproduce-the-manual-suite)
including wgpu-native and Chromium. Add NumPy to that Python environment.
From the checkout, choose a new project directory.

```sh
python3 -m pip install numpy
scripts/conformance/steps/install.sh ../my-footwork
```

The installer creates and audits a source kit, cooks the mesh, builds the
native and WASM libraries, plays the same tape on both, checks GPU readback
and writes `report.json` and 40 PNGs into the project. To try an edit,
change `app/steps.blood` and rerun the first two Python commands below.
The viewer only serves files from `web`.

```sh
cd ../my-footwork
python3 rebuild.py
python3 check.py
python3 -m http.server 8000 --bind 127.0.0.1 --directory web
```

Open [the local viewer](http://127.0.0.1:8000/). Scrub to tick 34 and
switch policies. Play at normal or quarter speed through ticks 39 and
44. The camera follows forward travel, so use the live sole readouts
for world-space drift. At tick 12 press **Jump here** to replace one input
and resimulate. **Original input** restores the tape. The viewer samples
a precomputed two-second replay and can skip display frames. A loop wrap
restarts the experiment.

## Where to change the application

* [Install](install.sh) selects `input`, `physics`, `assets`, `animation`
  and `gfx` with the lit adapter. The only additional dependency is
  `bloodshot`. Rust and wgpu-native remain separate host requirements.
* [Cook](cook.py) reuses the [rig importer](../../../examples/rig-view/knight.py)
  and its SHA-256 check. It uses a local `target/Knight.glb` if present or
  downloads the pinned [CC0 KayKit Knight by Kay Lousberg](../../../examples/rig-view/CHARACTER.md).
  It retains Running_A and adds Walking_A, Walking_Backwards and Jump_Idle
  from that same file. The six-part mesh has 3,716 vertices and 41 joints.
  Node IDs and leg ranges here belong to that asset alone.
* [Drive](steps.blood) applies the jump edge through `input.sample` and
  commands velocity in Rapier. It reads back the root and the translating
  deck. Walking, running and reversing share a normalized phase. At every
  clip change the application freezes the previous pre-IK pose and calls
  `animation.fade_locals` for nine ticks. Corrections never feed into the
  next blend or physics step.
* For each leg, the application casts below its lowest animated vertex,
  excluding the ball. A positive support query, root contact and a
  separation below 45 mm can acquire a plant. It retains that **same
  vertex** and a point on the deck, with a three-tick fade and a 14-tick
  hold limit. The sole offset converts this to an ankle target for
  `animation.plant_feet`. Only the root collides.
* Full IK allows up to 45 mm of visual root drop. Limited pull caps
  horizontal correction at 340 mm and tapers it beyond 700 mm. It also
  lifts the visual mesh to clear the probed plane. That can move the
  entire visible character away from its physical root.
* [Native](capture.c) and [browser](steps.js) hosts reuse the rig viewer's
  texture layout, camera and batch functions. [The test](check.py) compares
  every pose palette and trace, then reads the actual skinned vertex buffers
  on both targets at ticks 34, 44, 70, 97 and 106. It checks them against
  CPU deformation and restores camera travel to verify both sole markers.

## What the measurements mean

The [reference](reference.json) uses Linux x86-64, Blood 0.0.25,
wgpu-native 29.0.1.1 and Chromium with SwiftShader. These are software
rendering checks. Times cover a single 120-tick call including GLB parsing,
world creation, simulation, CPU skinning, measurement and world teardown.
They exclude rendering. They cannot establish a frame budget.

| Policy | Peak vertex step at a switch | Peak over all ticks | Deepest visible penetration | Reachable RMS | Unreachable RMS | All RMS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Cut | 763 mm | 763 mm | 73 mm | — | — | — |
| Fade | 46 mm | 214 mm | 114 mm | 127 mm | 481 mm | 282 mm |
| Full IK | 148 mm | 420 mm | 170 mm | 5.7 mm | 201 mm | 109 mm |
| Limited pull | 110 mm | 279 mm | 0 mm | 22.8 mm | 278 mm | 152 mm |

Step is the largest displacement of any corresponding vertex in world
space over one fixed tick. Penetration uses the lower of the two visible
leg meshes relative to the level deck. Drift is the 3D RMS distance from
the retained vertex to its moving anchor. The hard cut changes touchdown
times and is excluded from the paired drift comparison. The other three
policies use identical anchors and all 102 full-weight observations.
The full IK limb span after rate-limited root drop defines a fixed split
of 72 reachable and 30 unreachable observations, with 10 µm tolerance.
The limited policy never reclassifies a goal after reducing its pull.

**The complete trace misses the 30 mm target.** The limited policy keeps
the mesh above the plane, but offsets its visual root by up to 89 mm and
increases overall drift relative to full IK. These deliberately difficult
reversals and a 5 m/s landing expose the cost of holding a plant after
the authored motion has moved on. A production application needs contact
markers and a release policy suited to its clips.
