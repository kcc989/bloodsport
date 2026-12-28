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
