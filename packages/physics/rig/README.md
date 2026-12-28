# Rigid bodies and skeletal poses

`physical_pose` is an optional Blood adapter over `physics`, `animation`
and Bloodshot's quaternion and transform operations. The base physics
package has no animation dependency. See [the consumer manifest](../../../examples/physics/character/package.blood)
and [its staged build](../../../examples/physics/character/verify.sh)
for workspace membership and the physics FFI grant.

## Frame convention

A `Binding` selects a body handle and a **source node index**. The offset
is the frame of the body expressed in that node's coordinates. For a
link pointing down with the node at its upper hinge, an identity rotation
and (0, −0.5, 0) m offset place its center half a meter below the hinge.
Supply a rigid transform from model to world as `model`. All lengths
use the same units as the physics scene.

```text
nodeWorld = parentWorld × nodeLocal
bodyWorld = nodeWorld × offset
nodeLocal = inverse(parentWorld) × bodyWorld × inverse(offset)
```

The model frame is the parent of root nodes. Local rotations use
Bloodshot unit quaternions (x, y, z, w). Each skin joint can refer to
any node. Inverse-bind palette matrices belong downstream of the bridge.

## Application loop

1. Call `physical_pose.bind(asset, bindings)` once per mapping. The Rig
   copies bindings and hierarchy order. It checks parent-first traversal,
   unique nodes and bodies, and offsets. It never creates bodies or joints.
2. Sample node channels with `animation.sample_locals`. Pass the result
   to `rig.targets(model, locals)`. It returns owned body poses in binding
   order without checking world liveness. Submit each accepted pose with
   `w.set_target` for position kinematics. Handle failures explicitly.
3. Step the world on the application's schedule. To hand off, call
   `w.release_motion` after the last authored step. The sample creates
   hinges at this time because a joint requires a dynamic endpoint.
   The caller chooses limits, motor policy, contacts and release timing.
   These are separate mutations. Discard or recover the world if setup
   fails partway through.
4. Between mutations, call `rig.locals(w, model, base)` to read solved
   bodies. It reconstructs node locals under their solved parents.
   Unbound nodes keep their base locals. Anchor drift remains visible in
   local translation. Use `animation.blend_locals` for optional presentation
   blending, then `animation.pose_skin` for the final node frames and palette.

Calls return None on invalid data. A stale body fails readback. Rebuild
bindings after restoring or replacing a world. Use the same hierarchy and
exact node count as at bind time. This version accepts rigid TRS channels
only. It rejects matrix nodes, scales other than one, nonfinite values,
translation components outside ±1e6 and quaternion squared lengths more
than 0.0001 from one. Bake scale into geometry and offsets before use.
Binding checks duplicate bodies pairwise. Both per-frame operations
allocate owned vectors and traverse the hierarchy linearly. Body reads
use scalar position and rotation queries. No automatic body-to-bone
matching, constraint synthesis or correction is performed.

## Replay the three-link mechanism

Run `examples/physics/character/verify.sh --web`, serve its printed web
directory over HTTP and open `handoff.html`. Select a tip mass and step
rate. Scrub across release and mid-blend. For native-only testing omit
`--web`. The script also stages `handoff.py` beside `motion.so`.

[The fixture](../../../examples/physics/character/handoff.blood) reuses
the dimensions and masses of the [driven linkage](../../../examples/physics/ARTICULATED.md).
One second of authored local rotation tracks moves three position
kinematics. At release their local angles are 0.45, −0.25 and 0.35 rad.
The test checks the endpoint from the cumulative angles and checks
position, planar orientation and linear and angular velocity across
release. The free links swing under gravity with ±0.7 rad hinge limits,
12 solver iterations and one outer step. No impulse cache determines
the transition. The tip node is unbound. The last half second blends
only the visual pose back to the held clip endpoint. No second mode
switch or teleport occurs.

| Hz | Tip mass | Peak anchor separation | Tip travel in first dynamic step |
| ---: | ---: | ---: | ---: |
| 30 | 1 kg | 0.565 mm | 34.77 mm |
| 30 | 8 kg | 3.182 mm | 35.46 mm |
| 60 | 1 kg | 0.143 mm | 18.61 mm |
| 60 | 8 kg | 0.888 mm | 18.77 mm |
| 120 | 1 kg | 0.036 mm | 9.61 mm |
| 120 | 8 kg | 0.230 mm | 9.65 mm |

Peak center reconstruction error was below 0.72 µm on Linux. This
measures the mapping arithmetic. Anchor separation measures constraint
error. Travel after release includes retained momentum and gravity.

## Velocity and motor targets

When the solver already has a valid kinematic velocity, keep it with
`release_motion`. For an externally sampled pose, call
`physical_pose.estimate(previous, current, local_center, seconds)` on
**each body** after applying model and binding offsets. It returns an
optional `physics.BodyState` for `set_state` or `recreate`. Supply the
body-local center of mass. Zero works for the centered rods here.
The position stays at the body origin. Linear velocity is the secant of
the two world COM positions. Angular velocity in rad/s comes from the
shortest world rotation `current × inverse(previous)` divided by time.
This is a two-sample estimate. Sample often enough to keep rotation
below π per interval and invalidate history at cuts, changes of reference
frame or changes of COM. A wrapped revolution cannot be detected.

Both helpers reject non-unit rotations (squared norm tolerance 0.0001)
and ambiguous half turns (absolute relative quaternion w below 0.000001).
The estimator accepts 1 µs through 1 s and bounds each position, local
center and velocity component to ±1e6. Use scene-appropriate limits
before applying a state. At large world coordinates float rounding can
dominate small motions.

`physical_pose.hinge_target(left, right, axis)` takes world body rotations
in attachment order. It returns signed radians about the common local
hinge axis, assuming aligned frames at zero. It uses the relative
rotation `inverse(left) × right` and rejects off-axis rotation-vector
residuals over 0.0001 rad or axis lengths outside [1e-6, 1e6]. It does
not unwrap, apply limits or choose gains. A caller can reject an
unreachable goal before submitting a position motor.

## Recovery comparison

![Motor recovery at 60 Hz in Chromium](../../../examples/physics/character/evidence/recovery.png)

In `handoff.html`, compare **Motor recovery** and **Passive control**.
Both estimate release velocities at 1 s, then switch to 120 Hz solver
substeps at 2 s with targets sampled at the selected outer rate. The
driven run eases each measured hinge coordinate to its held authored
target over 1 s with cubic smoothstep. This example uses Rapier position
motors with stiffness 50000, damping 4000 and maximum 300. These gains
are specific to this rig and stepping schedule. The world stays dynamic
through the display fade. At 4 s the skeleton exactly reaches the clip,
but gravity and finite drive strength leave a measurable physical gap.

| Outer Hz | Tip kg | Driven tip gap at 4 s | Passive tip gap at 4 s | Driven tip center speed at 4 s |
| ---: | ---: | ---: | ---: | ---: |
| 30 | 1 | 23.9 mm | 74.1 mm | 0.0013 m/s |
| 60 | 1 | 23.9 mm | 75.9 mm | 0.0013 m/s |
| 120 | 1 | 23.9 mm | 76.8 mm | 0.0013 m/s |
| 30 | 8 | 77.1 mm | 266.2 mm | 0.0253 m/s |
| 60 | 8 | 78.8 mm | 265.0 mm | 0.0356 m/s |
| 120 | 8 | 79.6 mm | 265.5 mm | 0.0408 m/s |

Linux results across these six runs kept anchor separation under 3.19 mm.
At 30 Hz with an 8 kg tip, a preliminary single-step drive left a 472 mm
gap. Changing the solver schedule materially affects the outcome.

The release check compares planar poses and velocities immediately
before and after switching. Across both masses and all rates, estimates
changed net linear momentum by under 0.00005 kg·m/s and summed rod spin
by under 0.000001 kg·m²/s. Clearing velocity changed them by 1.69–8.12
and 0.098–0.413 respectively. Spin uses each cuboid's own COM inertia
about z, excluding orbital angular momentum. These are transition
measurements before solving hinge constraints. The motors and gravity
subsequently change momentum.

### Optional humanoid check

Prepare the [CC0 KayKit Knight export](../../../examples/rig-view/CHARACTER.md)
from Kay Lousberg using the existing rig-view importer, then run

```sh
POSE_KNIGHT="$PWD/target/rig-view/web/knight.glb" examples/physics/character/verify.sh --web
```

The test checks the export digest before passing the GLB to Bloodshot.
It samples Running_A at 0.2 s and one 60 Hz step later. Nine independent
kinematics follow hips, spine, chest, left arm and left leg nodes. The
fixture discards only scale rounding within 1e-5 of unit length in the
difference vector. The SDK still requires exact unit scale. The test
round-trips positions through the hierarchy and compares estimated
release velocities to the solved ones. It exercises mapping and handoff
only. The Knight has no simulated anatomical limits or motor tuning.
