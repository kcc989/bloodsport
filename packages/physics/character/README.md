# Optional capsule motion

The `character` Blood package depends only on `physics`. Applications
supply time, acceleration, gravity, any external travel and the current
state. The package stores no controller instances. It never steps the
world, changes rigid bodies, selects an animation or reads input.

## Try the consumer

Run `examples/physics/character/verify.sh` from the repository root for
native tests and the [animation consumer](../../../examples/physics/character/main.blood).
Add `--web` for the WASM comparison. This needs the physics package's
Blood and Rust toolchains and, for Chromium, Python Playwright.
Set `CHROMIUM=/usr/bin/chromium` for a system browser.

The script creates an isolated workspace under the backend target
directory. These two optional packages are outside the default workspace
member list. To integrate them, include `packages/physics` and
`packages/physics/character` in your workspace, build the native archive
as described in the [physics guide](../README.md), and grant FFI on both
dependencies as in the consumer manifest. Animation and Bloodshot are
needed only for the sample.

## One tick

```blood
let input = character.Intent {
    acceleration: physics.Vector { x: 2.0 }
    gravity: physics.Vector { y: -9.81 }
}
let tick = character.advance(world, shape, state, input, 1.0/60.0, 0.1).get()?
state = tick.next
```

Run inside a physics.Solver capability and handle a missing result. Start
with `character.State { center: physics.Vector { y: 1.01 } }` for a
0.25 m radius, 0.75 m half-segment capsule on a Y=0 plane with 1 cm offset.
Use a clear initial pose. Resolve initial overlap separately with
`World.recover_capsule`.

* Supply a time step in [0.000001, 1] seconds. Ground probe reach in
  meters must be at least the capsule offset. Inputs use the base physics
  bounds of ±1,000,000 per component. Invalid movement, invalid timing
  and stale worlds return None.
* Semi-implicit Euler updates velocity in m/s by the sum of both
  accelerations in m/s² times dt. Requested displacement is that velocity
  times dt plus root_delta and support_delta, both in world meters.
  These two inputs are consumed once. The host schedules rigid simulation
  independently and chooses how to divide inputs across substeps.
* `movement` contains the actual controller displacement and contacts.
  `actual_velocity` includes external travel and sliding. `residual` is
  requested minus actual displacement, including snap, step, platform
  carry or sliding. Do not assume it belongs exclusively to root motion.
* `probe` reports the nearest surface in reach. A miss or failed probe
  leaves support Airborne. For nonascending requests, positive-facing
  surfaces within offset plus 2 mm of normal clearance are Walkable or
  Steep according to climb_angle. Ground classification is a final-pose
  sample. Rapier's `movement.grounded` uses its own contact criteria.
* On walkable ground the next velocity drops its downward component along
  up. Other blocking contacts remove inward velocity in traversal order.
  This is a single pass. Use short steps for corners and fast rotation.
  The application owns speed limits, steering and all behavior decisions.

## Drops and explicit ground attachment

`Intent.snap_limit` defaults to None, preserving the capsule controller's
own snap behavior. Set Some(0.0) to disable snapping for this tick, or
Some(meters) to authorize a bounded downward correction. Either explicit
setting disables the underlying Rapier snap. The value must be finite,
nonnegative and no larger than probe reach. Include enough extra reach
for the capsule clearance above a slope.

The helper resolves ordinary movement first. It rejects attachment while
the requested displacement or integrated velocity points upward. For a
walkable first sweep hit it computes the travel needed to leave the
configured normal offset. Corrections above 2 mm and within the limit
require a second walkable hit on the same collider at the proposed pose.
No correction is applied across a miss, steep first hit or excessive gap.
A fall due to velocity and gravity is separate from this correction.
The limit bounds only the extra snap.

Read `Feedback.snapped` for the positive downward correction in meters.
The center, movement, residual, actual_velocity and final probe all
include the correction. Integrated velocity excludes the snap. The
original movement contact list does not gain a synthetic contact. Use
the final probe for the supporting collider. A probe can see a floor
during free fall while support is still Airborne.

The **Deck drop** course changes floor height before sampling carry on
ticks 30 and 90. Its application authorizes positive snap only when the
previous tick was Walkable. Use a 45 cm limit, then reset and try 85 cm.
The 40 cm drop needs about 39.7 cm of extra travel after gravity. The
80 cm drop exceeds the smaller limit and produces 23 airborne ticks.
The larger limit follows both changes immediately. A host that continues
to authorize positive snap while falling will attach earlier.

This package has no foot-lock state. Ground attachment moves the capsule.
Pose and stance ownership stay with the application and animation package.

## Root motion and rotating supports

Sample `animation.root_motion(asset, root, start, end)` for a top-level
node. Split looping intervals at the seam. For a nested node use
`animation.node_motion`. Transform the parent-local displacement through
the caller's orientation and unit conversion into world meters. Pass it
as root_delta. The example uses matching axes and scale. Apply the
returned rotation in the application, and remove the consumed translation
from the rendered local pose to avoid moving twice. Use the resolved
center for rendering. The example samples a synthetic linear 3 m track
over 60 ticks. Its wall limits travel to about 1.64 m.

For a dynamic platform, capture its pose before stepping, then request
`world.point_delta` for the previous center or contact witness. Pass the
result as support_delta. Rapier transfers kinematic motion automatically.
Omit a duplicate carry input. External deltas are combined into one
straight sweep, so subdivide curved paths in the caller.

## Interactive stride study

The verification script leaves a native lab and, with `--web`, a browser
lab under the Rapier target directory. Run from the repository root.

```sh
CHROMIUM=/usr/bin/chromium examples/physics/character/verify.sh --web
python3 backends/physics-rapier/target/locomotion/lab.py
python3 -m http.server 7315 --bind 127.0.0.1 --directory backends/physics-rapier/target/locomotion/web
```

In the terminal select surface 0, enter `120 0 0 8 1`, then
`52 0 2 8 1`, `25 0 0 8 1` and `quit`. Each line specifies ticks,
target X and Z speed (m/s), acceleration limit (m/s²) and root gain.
In the browser open http://127.0.0.1:7315/, click **+1 cycle** twice,
set Strafe to 2 m/s and run again to clear the wall. **Brake** sets both
speed targets and root gain to zero. The current acceleration limit
controls braking. A zero limit preserves current planar velocity.
The host pauses when the capsule travels outside the view limits.

### Composing steering and animation

```blood
let a = character.steer(state.velocity.clone(), target, shape.up.clone(), limit, dt).get()?
let input = character.Intent {
    acceleration: a
    gravity: physics.Vector { y: -9.81 }
    root_delta: sampled_world_delta
    support_delta: carry
}
let result = character.advance_root(world, shape, state, input, dt, 0.15).get()?
state = result.tick.next
```

`steer` approaches a planar velocity target with a single acceleration
magnitude limit. It ignores the component parallel to up and clamps
the last increment to prevent overshoot. Gravity remains a separate
input. The caller chooses world-space targets, time step and controls.

`advance_root` computes the incremental effect of a root request by
subtracting the displacement of a baseline query with zero root from
the complete query at the same world state. For a zero root it performs
just one query. Apply only `tick.next`. `achieved` and `residual` describe
the root contribution. `tick.residual` still covers all inputs. A root
request may cause a step, slide or change in support, so the incremental
result can have perpendicular components or exceed the requested length.
This comparison does not attribute forces or imply a unique decomposition.

[The authored clip](../../../examples/physics/character/stride.blood)
contains nine keys each for root, pelvis and two foot targets. A one-second
cycle advances 1.4 m. Blood samples 60 poses using animation.root_motion,
sample_locals and reach3d. Both leg segments are 0.52 m. Marker IDs 1 and 2
at 0 and 0.5 seconds are left and right touchdown cues. The host includes
the start once per loop. Cues are authored timing metadata. They may occur
in midair, during braking or while blocked. Use the independent support
sample to decide how to react.

### Terrain and support-relative travel

Pass a slice of world-space nominal sole positions to
`character.sample_feet(world, soles, character.FootProbe {})`. The defaults
cast from 30 cm above each sole to 45 cm below it along negative Y.
Set `up` for another orientation, `max_angle` in radians for the slope
cutoff and `filter` for collision groups or an excluded body. The query
always skips sensors. Use at most 256 positions. The outer option
indicates request success. The vector keeps the original order and
contains one optional sample per position. An empty list still checks
the world and any excluded body. A stale handle fails the request.

* A missing slot is a miss. For hits, positive height means the ground
  lies above the nominal sole along normalized up. The sample includes
  the world point, normal, collider and material-point velocity.
* The nearest solid wins even if steep. A zero-distance hit is Blocked,
  including a start on or inside a collider. Avoid planting on that
  result. Choose enough starting clearance to clear the expected tread.
* These are point samples. Check several positions for a wide sole.
  Samples alone cannot establish continuous clearance or stability.

Capture `character.anchor(world, hit.collider, point)` before the host
steps the world. Use the previous capsule center for rigid carry or the
old foot point for slip. After the step,
`anchor.travel(world, displacement)` returns the rigid displacement of
that point and the actual displacement minus that carry. Pass zero
displacement when only carry is needed. The reference pose stays fixed
until the caller captures again. Removed colliders invalidate anchors.
Recheck support on every transfer. Kinematic motion can already be part
of the controller response. The example uses explicit dynamic carry.
[The course](../../../examples/physics/character/course.blood) passes
the same interval to animation.travel_feedback for projected progress.

### Short steps

The 60 Hz stride originally stalled against a 20 cm riser when individual
requests covered only 2–3 cm. `character.probe_step(world, shape, center,
travel)` handles short planar requests no longer than the capsule radius.
Enable a positive step_height and step_width. Two downward probes near
and beyond the leading edge must meet the same nearly level collider at
the same height. The helper checks the requested rise against the height
budget, sweeps upward for headroom and checks the raised forward path.
A miss, excessive height, obstruction or invalid input returns None.
The helper never moves a body.

The host approves only the two static treads. It starts a lift from
walkable support, then holds height across the lip while the same tread
continues to pass the probe. It resolves the actual horizontal request
from the raised center. This vertical adjustment is separate from the
per-tick root and carry measurements. Recheck each tick. Two samples do
not prove continuous tread width across holes or disjoint shapes.
The base controller remains responsible for ordinary movement.

### Presentation and correction limits

Select **Two steps** or **Moving wall** in the browser, or enter 5 or 6
in the terminal. The lab sweeps two 9 cm spheres forward along the knee
lanes. It shortens the stride as measured clearance falls from 67 to
31 cm. Live collider bounds drive the obstacle display. The wall can
move independently. The two downward samples use 40 cm above and 50 cm
below the nominal sole. Leg goals adjust only on walkable surfaces
during support or an approved step. The lab uses animation.reach_drop on both
targets and takes the larger required descent. It leaves 0.1 mm of reach
in reserve for the two 52 cm links. animation.plant_surface solves each
chain and aligns its tip to the selected normal. The displayed sole angle
comes from the solved socket. The physical center stays unchanged.

This example resolves a fresh goal each tick. For a persistent stance,
see the [animation contact lab](../../../examples/animation/lock/README.md).
The host owns anchor lifetime and fade timing. Physics only reports support
motion and surface samples.

The host caps goal corrections at ±25 cm and pelvis descent at 23 cm.
On the 40 cm drop the low target can therefore remain 15 cm above the
surface. A near-zero IK residual means the limited target was reached.
It does not establish actual foot contact. The lab does not lock feet
through stance or check every limb against arbitrary obstacles.

### Replay and profile

The hosts compare 60 authored poses to 1e-5 per component. They compare
1,437 ticks of physical state, probe and pose data to 1e-4 across braking,
strafe, rotating support, 20° and 55° slopes, a ledge, stairs and fixed
and moving walls. Two cycles requested 2.8000 m and achieved 2.1402 m
before bypassing the fixed wall. Native radius drift on the 1.5 m deck
was 0.0022 mm over 120 ticks. After two 20 cm rises and the drop, the
3.5 m course finished within 0.71 mm of requested X travel. Maximum
vertical IK error against the limited goals was below 0.001 mm.

The separate 128-controller run uses one host call per tick, one shared
floor, staggered clip phases on half the actors, steering on all actors,
and braking after tick 35. It checks final positions and velocities across
hosts. Actors do not collide with one another. Timers include the solver
step, steering, collision and probe queries, and state writeback. Clip
preparation and rendering are excluded. After ten warm-up frames, 60
samples on Linux x86-64 (Xeon Platinum 8573C) measured median / p95
0.307 / 0.366 ms native and 0.700 / 1.000 ms in Chromium 156. Timing
includes host overhead and depends on browser clock resolution.

## Independent drive and facing

The pure functions in [planar.blood](planar.blood) let the application
choose movement axes independently from facing. Apply the returned velocity
once **before** calling `advance` or `advance_root`. Keep the returned facing
in the application. No animation, root rotation or rigid body is changed.

```blood
let forward = physics.Vector { x:1.0 }
let longitudinal = character.AxisResponse { acceleration:4.0, friction:4.0 }
let lateral = character.AxisResponse { acceleration:3.0, friction:5.0, drag:0.5 }
state.velocity = character.axis_velocity(state.velocity,forward,shape.up,
    2.0,0.0,longitudinal,lateral,dt).get()?
facing = character.turn(facing,physics.Vector { z:-1.0 },shape.up,1.57079633,dt).get()?
```

- `axis_velocity` projects forward onto the plane perpendicular to up.
  Positive lateral is up cross forward. Target speeds are signed m/s.
  Vertical velocity is preserved. Each component approaches its target
  without overshoot at the configured acceleration, or at the friction
  rate when that target is exactly zero. Both rates are in m/s². A reversal
  with a nonzero target uses acceleration. Set friction to zero to coast.
  The final component is divided by `1 + drag * dt` every tick, including
  during acceleration. Drag in inverse seconds can reduce cruising speed.
  This is discrete damping. The result depends on the chosen tick interval.
- `turn` returns a planar unit vector. Supply an aim vector, planned velocity,
  or actual support-relative travel as desired direction. Zero desired
  direction holds facing. The shortest turn is limited to rate in rad/s
  times dt, with the positive direction about up for a half-turn tie
  (absolute sine below 1e-7 on the opposite side).
- Both accept 1e-6 through 1 second, bounded finite vectors and scalar
  magnitudes up to 1e6. Rates must be nonnegative. Degenerate up, forward
  or facing, and nonzero directions parallel to up, return None.
- After the move, `tick.surface_motion(shape.up,carry)` subtracts the
  displacement of the support point measured by `Anchor.travel`. For fixed
  ground pass a zero vector. The result gives the contact normal, cosine
  of the slope angle, tangent displacement and signed normal displacement
  in meters. Positive separation means travel away from the surface.
  Airborne ticks return None, even with a nearby probe. Check `tick.support`
  to distinguish steep and walkable terrain. The final surface plane
  approximates travel across edges and multiple surfaces.

### Reproduce braking measurements

After verification, run
`python3 backends/physics-rapier/target/locomotion/lab.py --drive 1 4 4 0 90`.
Arguments select level (0) or 20° downhill (1), acceleration, friction, drag
and turn rate in degrees/s. The browser's **Braking and facing** plot uses
the [same Blood simulation](../../../examples/physics/character/drive.blood).
This track uses gravity and an explicit 0.1 m ground snap at 60 Hz.

At 4 m/s² acceleration and friction with zero drag, the capsule accelerates
to 2 m/s, then brakes after one second. The first tick below 1e-5 m/s occurs
0.5 s after braking begins. A simultaneous 90° turn takes 1 s at 90°/s.
Tangent travel during braking was 0.48333 m on level ground and 0.51659 m
downhill. The flat result is the sum of 29 nonzero semi-implicit steps.
After the drive stopped, the solver still moved the capsule 3.27 mm along
the slope over the remaining 1.5 s. The plot reports this separately.
No automatic anchoring or foot locking is applied.

### Optional rest on a known support

To compare the two policies, select **20° descent** in the braking plot
and change **After braking**. The native `--drive` command above prints both.
The [track](../../../examples/physics/character/drive.blood) requests rest
only on ticks that **start** at zero drive speed, after braking. The
existing `advance` and `advance_root` behavior is unchanged.

```blood
let result = character.advance_rest(w,shape,state,input,dt,reach,expected).get()?
let held = result.held
state = result.tick.next
```

Pass the collider previously approved by the application as `expected`.
This stateless helper tries one tick without gravity. It accepts the result
only under all of the following conditions.

- State velocity, commanded acceleration, root travel and support carry
  are exactly zero. Gravity is nonzero and directly opposite the up axis.
- A probe finds the same collider within 2 mm of the capsule offset,
  with positive clearance, zero contact-point velocity and a walkable
  slope strictly below the configured slide angle.
- The gravity-free query neither snaps, slides nor displaces the capsule.

On success `held` is true and `tick.requested` reflects the omitted gravity.
Use `tick.support` for the probe classification. Rapier may leave its
movement grounded flag false for an empty sweep. Otherwise the helper
uses ordinary `advance` with the original inputs, including any explicit
carry. A stale support cannot authorize rest. Invalid motion queries still
return None. A rejected trial can cost two queries. The caller remains
responsible for tracking moving supports, selecting carry and deciding
when to release or request rest. There is no velocity dead zone or foot lock.

**Cause and measurements.** Rapier 0.22.0 in
`src/control/character_controller.rs` removes unrequested downhill slide
on gentle grades, then adds the contact normal times its default
`normal_nudge_factor` of 0.0001. Repeating a downward gravity request at
rest can therefore move the capsule horizontally. In the
[grade fixture](../../../examples/physics/character/support.blood),
one 60 Hz gravity tick at 10°, 20° and 35° moved X by 17.365, 34.202 and
57.357 micrometers, matching 0.0001 × sin(grade) meters. Held travel was
zero on each. At 55° both policies slid about 1.364 mm horizontally.
Lowering both slope thresholds also preserved intentional sliding at 20°.

In the default 20° braking trial the two policies matched through the stop
and the entire turn. Subsequent travel was 3.27 mm with continuous gravity
and zero with rest. Across all 4,199 native acceleration, friction and drag
slider combinations at 90°/s, peak post-stop travel was 4.754 mm versus
0.046 mm or less. In 82 cases the measured speed dropped below the plot's
1e-5 m/s threshold one tick before the exact zero required by the helper.
The full grid was a local experiment. Automated native and Chromium tests
compare four paired tracks and a translating, rotating deck. Over 180 ticks
at 0.5 m/s and 1.5 rad/s the peak native support-relative position error
was 7.93 micrometers. The stopped deck accepted rest, then removing it
restored downward velocity on the next tick.

## External impulses, barrier response and landing

Run `examples/physics/character/verify.sh --web` and serve
`backends/physics-rapier/target/locomotion/web` over HTTP. Open **Impulse study**
from the motion lab. Run the 3.5 s trace or scrub to a collision, impulse
or deck contact. The side view compares the amber requested endpoint with
the resolved capsule center. The overhead view shows the moving support.
Set vertical impulse to zero to test the ledge without a launch.

The native terminal consumer prints one row per tick. For example, run

```sh
cd backends/physics-rapier/target/locomotion
python3 impact.py 0 10 8 3 6 0.5
```

Arguments are the fast probe flag, X and Y impulses in N·s, air acceleration
and ground friction in m/s², then first-contact restitution. Use
`1 10 8 3 6 0` to exercise the thin barrier at high speed.

### Integration

Both [response functions](impact.blood) are pure. Applications can use them
independently of the controller or any animation package.

- Call `impulse_velocity(velocity, impulse, kg)` once per external impulse.
  It adds impulse divided by virtual mass in kg, independent of dt. The
  mass must be in [1e-6, 1e6]. This does not push any rigid body.
- Call `impact(incident, surface, normal, restitution, tangent_loss)` for a
  selected contact. Inputs are world velocities in m/s and an outward
  normal toward the capsule. Supply surface velocity at the contact point
  for moving geometry. Zero is appropriate for a stationary barrier.
  The helper normalizes the normal, subtracts surface velocity and returns
  positive closing speed for inward motion. It reverses the closing
  component scaled by restitution, retains the tangent multiplied by
  `1 - tangent_loss`, and adds surface velocity back. Both coefficients
  are in [0, 1]. Separating and tangent motion pass through unchanged.
  The result is a proposed outgoing velocity for a subsequent tick.
- The helpers reject nonfinite inputs, vector components above 1e6 in
  magnitude, near-zero normals and out-of-range output velocities.
  They do not solve simultaneous contacts or sweep remaining time after
  an impact. Keep `advance`'s clipped velocity unless the application
  explicitly replaces components. Read actual travel from
  `movement.displacement`, independent of that choice.

The [Blood course](../../../examples/physics/character/impact.blood) uses
a 2 kg virtual mass at 60 Hz. It selects `AxisResponse` from previous
support, uses zero air friction, and adds the external impulse after
steering on tick 45. It uses a measured wall normal only on first impact,
replacing X while preserving vertical contact clipping. Ground X braking
starts at tick 120. The lower deck moves along Z at 0.4 m/s. Each supported
tick uses `Anchor.travel` across one world step to measure carry.
The demo controls and sequence are application decisions.

### Observations

The seven paired fixtures each run twice on Linux and twice in Chromium.
All 18 fields per tick are compared across targets within 1e-4. Ticks
start at zero. These are measurements for this geometry and schedule.

| Trial | Observed result |
| --- | --- |
| Accelerate into barrier | First contact at tick 27 at 4 m/s. Restitution 0.5 gives 2 m/s outward. |
| High-speed probe | X request −4.0033 m, actual −1.2299 m. The 0.25 m radius capsule stayed outside the near face of the 0.02 m wall. |
| Air acceleration 0, 3, 8 | X speeds at tick 70 were 5.20, 3.95 and 3.00 m/s. |
| Default impulses 10 and 8 | Deck landing at tick 99, 4.993 m/s downward before clipping, vertical speed below 0.001 m/s afterward. |
| Ground friction 6 versus 12 | X stopped at tick 149 versus 134, below 1e-4 m/s. |
| Zero vertical impulse | Left the ledge at tick 75 and landed at tick 94. |

Peak Z slip after landing was below 0.04 mm in the native fixtures. The
tests bound it to 1 mm. The high-speed fixture checks a single stationary
barrier. It offers no general guarantee for arbitrary thin or moving
geometry. Some extreme slider combinations can remain in motion at the
end of the displayed interval.

## Simultaneous contacts

Use `project_velocity(incident, planes)` for a frictionless, inelastic
response to several surfaces at once. Supply world velocities in m/s.
For each `VelocityPlane`, point the normal toward the mover and use the
obstacle velocity at the contact point. A stationary surface defaults
to zero velocity. For example, given two selected capsule trace samples
and a proposed next velocity, a caller can evaluate

```blood
let next = character.project_velocity(proposed, [
    character.VelocityPlane { normal:a.normal.clone(),surface:a.surface_velocity.clone() },
    character.VelocityPlane { normal:b.normal.clone(),surface:b.surface_velocity.clone() }
])
```

For a rigid pair from `contact_motion(left, right)`, the supplied normal
points toward the right body. Use the left velocity as the surface for
that direction. Rapier still solves the two-body dynamics. This helper
only computes a candidate translational velocity. It applies no reaction
impulse, position correction, bounce, tangential drag or time step.
The caller selects active constraints, handles infeasibility and decides
when to update velocity. A stair riser can be clear after climbing it.

The objective is the smallest Euclidean change satisfying
`dot(normal, velocity - surface) >= 0` on every plane. The helper
normalizes and sorts up to 16 planes and checks projections onto faces,
edges and vertices in f64. Empty input preserves velocity. The worst
case checks 696 candidates against all planes. It skips near-dependent
directions (cross magnitude or absolute determinant at most 1e-10).
Feasibility allows 1e-8 m/s inward during the search. Check
`max_inward` after f32 rounding against your own tolerance. None means
invalid input, too many planes, incompatible constraints such as closing
opposing walls, or no numerically resolved bounded answer. Vector
components must be finite and within ±1e6, including the result. Normal
length must exceed 1e-8.

### Reproduce the corner study

Run `examples/physics/character/verify.sh --web`. Serve the printed web
directory and open `corner.html`. For the same native inspection run
`python3 backends/physics-rapier/target/locomotion/corner.py 1 1` with
wall speed (0–2 m/s) and proposal scale (0–1).
[The consumer](../../../examples/physics/character/corner.blood)
sweeps a capsule through (−1, −1, −2) m at the current body poses.
It travels about (−0.5, −0.5, −1) m. From 20 callbacks including repeats,
the app selects one converged hit per known planar obstacle within
5 mm per axis of final travel. This is a fixture-specific selection.
The sweep and next-velocity proposal are separate. The experiment
does not integrate moving geometry or test continuous collision detection.

For wall speed s, the ideal bounds are X ≥ s, Z ≥ 0.75 X and Y ≥ s/4.
With stationary surfaces and proposal (−4, −4, −8) m/s, applying
`impact` once per face with zero restitution and tangent loss leaves
(−3.84, 0, −2.88) in ABC order and about (0, 0, −4.80) in reverse.
Both retain about 11.52 J/kg and violate a different wall. Joint projection
stops the mover. Static constraints admit zero so projection cannot
increase speed in exact arithmetic. Moving surfaces can supply energy.
At s = 2, a stationary proposal becomes approximately (2, 0.5, 1.5) m/s,
or 3.25 J/kg.

Across 81 cases, all six input orders gave bit-identical projected
velocities within each build. Reprojection changed velocity by less than
1e-5 m/s. Maximum measured inward speed was below 4e-8 m/s. Native Linux
and Chromium matched on the recorded fields in this run. These checks
measure repeated evaluation at one pose, not long-term solver stability.

[Long-running contact replay](../../../examples/physics/character/ENDURANCE.md)
feeds both responses back into a translating rigid-body wedge. It also
measures drift on a rotating deck and fast crossings of a moving wall.
