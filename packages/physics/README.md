# Headless 3D physics

Start with the [four-second physics loop](../../examples/physics/quickstart/)
for capsule motion, a hinged arm and optional scene streaming.

See the [coverage and gap matrix](COVERAGE.md) for fixtures and limits.

Run `examples/physics/verify.sh --web` from the repository root. The script
builds the locked Rapier archive, runs the native replay benchmark, stages a
two-package Blood workspace, checks and tests it, runs the Linux consumer
and builds the same drop test for the browser. Omit `--web` for native only.

Tested with Blood 0.0.25, Clang and LLD 19.1.7 on x86-64 Linux, Rust 1.90.0
with the wasm32-unknown-unknown target, and Chromium 156.0.8078.79.
For the browser, serve the generated files locally with
`python3 -m http.server 7314 --bind 127.0.0.1 --directory backends/physics-rapier/target/web`.
Open http://127.0.0.1:7314/ and expect PASS and a center height near 0.499 m.
Follow the tilt table link or visit /table.html. Move the slope slider to
resimulate two seconds, replay the sampled poses or toggle the bounds overlay.
Both builds must find the ball by ray and confirm its floor contact. Each
WASM module owns its memory. Only scalar values cross between instances.
The web example manifest enables linker imports only for the WASM build.

### Query replay

The verification script runs [the Blood query consumer](../../examples/physics/query_replay.blood)
against 3,696 cases across twelve input positions. The [Python driver](../../examples/physics/query_replay.py)
mixes seeded 32-bit patterns with signed zeros, subnormals, infinities,
NaNs and adjacent representable values around the documented limits.
It checks whether the query accepted the input. An accepted miss counts
as success. Each case must leave a known-good prepared cast usable.

Set `QUERY_SEED=0x5678` on the verification command to change the stream.
Default seed 0xb100d rejected 2,576 cases. With `--web` the exact input
words and native verdicts are written to query.bin. Run
`python3 examples/physics/browser_test.py` with Playwright and Chromium
after building to replay that packet twice and check the interactive labs.
The fixture fills and recycles all 4,096 prepared handles. It also removes
and replaces eight overlapping sensors for 64 rounds. It verifies the old
pair keys on delayed stops, creation order on new contacts, expired
colliders and event preservation after a rejected step. Coverage is limited
to the sampled values and the fixture geometry.

## Support lab

For a caller-owned velocity and animation example see the [optional character package](character/README.md).
For a skeleton driven by rigid bodies, see the [optional physical_pose bridge](rig/README.md).

Open [/lab.html](http://127.0.0.1:7314/lab.html) in the same build.
Run the stairs at 10, 25 and 40 cm step limits. Crouch to enter the low
passage, then try standing under the beam. Select the dynamic turntable
for a top view of a capsule riding a rotating body. Use Step for single
ticks. The terminal host runs with `python3 examples/physics/lab.py`
after a native build. Enter course 0 then `87 0.08 0.75 0.4`,
`14 0.08 0.3 0.4`, `1 0 0.75 0.4` and `quit` to reproduce blocked
standing. The four numbers specify ticks, travel per tick, requested
half segment and step limit in meters. Course 1 starts two meters from
the rotation axis. Try `60 0 0.75 0.4`. The host owns the ten-float
state buffer, input sequence and timing. The [Blood consumer](../../examples/physics/lab.blood)
uses the same solver calls on each host.

## Live sandbox

After the web build open /sandbox.html or follow **Live sandbox** from the
joint demo. Select the pendulum, terrain or motorized rig, or open a trusted
[BPSC 2–5 graph](GRAPH.md). **Step** advances 1/60 second in two substeps.
**Run** schedules at most four fixed steps per display frame. **Reset**
reinstantiates the original bytes. Use **Fit view** to reframe moving bodies.
The host offers X impulses and velocity motor commands by zero-based body
or joint ordinal. Gain is 60 and maximum force or torque is 20. Fixed bodies
reject impulses. Only hinge and slider joints accept motors.
Select **Motor speed** or **Motor off** and enter a joint ordinal to see
its type, endpoint bodies and live drive state. On the motorized rig,
joint 0 is a hinge and joint 1 is a slider. The displayed coordinate
changes as the world advances. The target changes when you apply a drive.

Try **Add force X** on body 2 of the pendulum. Enter 4 N with a Y
offset of 0.25 m above the current center of mass. The panel reports
4 N and −1 N·m. **Add torque Z** with 0.5 N·m leaves −0.5 N·m.
Step or run to see the angular velocity change. **Clear loads** removes
the applied force and torque. Existing velocities remain. The matching
terminal commands are `force 2 4 0.25`, `torque 2 0.5`, `step 1`,
`loads 2` and `clear 2`.

The native build also stages a terminal host with the same Blood entry
points. Run `python3 examples/physics/sandbox.py` for the pendulum, or
pass a .bpsc path. Try `step 15`, `push 2 0.05 0 0`, `step 15`, `reset`,
then `quit`. For the rig, pass
`backends/physics-rapier/target/sandbox/mechanism.bpsc` and use
`inspect 1`, `motor 0 -1.2`, `step 30`, `inspect 0` and `off 0`. The terminal
renders the projected line list after each change. The browser canvas uses the same
`World.debug_vertices` stream, with no renderer dependency in physics.

These examples cap input at 1 MiB, 256 bodies, 256 joints, 512 total
colliders and 8192 visible segments. Zero-membership colliders do not
appear in the debug stream. Graphs with no visible lines or excessive debug
geometry cannot be displayed. Keep workload budgets for your target.
Treat scene authors as trusted. `host_token()` and `World.from_host_token`
bridge the host's u32 world handle on its creating thread. Tokens are
process-local identifiers, grant no security isolation and can coincide
across separate WASM instances. Never persist or exchange them. Close
worlds explicitly when replacing a scene.

## Consumer contract

Add this package and your application to a Blood workspace. Grant the physics
dependency `allow_ffi` and provide `physics.Solver` as in
[the independent consumer](../../examples/physics/main.blood). Native consumers
need the generated `native/libbloodsport_rapier.a`. Keep world creation,
queries, stepping and explicit close on one thread and solver instance.
Handles are opaque and copyable. Closing frees the whole world and invalidates
all copies. Identifiers are never reused within the instance. At exhaustion,
creation fails. Invalid handles return None, false or Pair.Invalid.

Distances use meters, time uses seconds. Choose gravity and up axis.
Every body starts with one primary collider.
Use radii and half extents in [0.001, 10000]. Coordinates, gravity, velocities
and ray inputs must have magnitude at most 1e6 per component. Use 1–256
substeps, each lasting 1e-6 to 1 second. Use Kinematic for velocity control or PositionKinematic for pose targets.
Read rotation as quaternion xyzw. Both bodies must accept the other's
membership through their masks. Pair reports the final narrow-phase state
from stepping, so transient substep contacts may be missed. Sensors report
overlap without response. Rays normalize direction, include sensors, apply
the supplied membership filter and return the closest solid hit, including
distance zero from inside. A miss or invalid ray returns None. The first spatial query
after geometry changes or stepping rebuilds the shared Rapier query index.

## Solver settings and activation

Call `w.configure(SolverSettings { ... })` between steps. Use `w.settings()`
to read back the current values. Invalid updates return false atomically.

| Parameter | Default | Accepted | Meaning |
| --- | ---: | ---: | --- |
| iterations | 4 | 1–64 | Rapier solver iterations |
| pgs_iterations | 1 | 1–32 | Internal projected Gauss–Seidel iterations |
| stabilization_iterations | 2 | 0–32 | Internal stabilization iterations |
| extra_friction_iterations | 0 | 0–32 | Additional friction iterations |
| max_ccd_substeps | 1 | 1–32 | Internal CCD subdivision cap for bodies with CCD enabled |

`w.step(seconds, substeps)` divides the caller's duration into equal outer
steps. The caller still chooses the schedule. Each outer step uses the
current settings. The event substep field indexes these outer steps only.

For a dynamic body, `w.set_extra_iterations(body, count)` requests 0–64
additional solver iterations. Zero clears the request and is the default.
Out-of-range counts and invalid, fixed or kinematic bodies return false.
`w.extra_iterations(body)` returns the local request or None. Rapier 0.22
adds the largest request in each active solver island to the world count.
Contacts and joints can therefore extend the cost to other bodies. Rapier
may also group small components. Readback alone cannot tell you the
effective iteration count of a particular constraint.

Set this between steps. It leaves sleeping bodies asleep. Call `w.wake(body)`
if the application needs immediate participation. Solver checkpoints and
trusted same-target saves retain the request. Portable scene descriptions
only carry world settings, so reapply local overrides after instantiation.
See [the tuning profiles](../../examples/physics/endurance/#solver-tuning)
for a comparison using driven hinges and stacked loads.

`physics.travel_substeps(seconds, speed_bound, max_travel)` optionally
sizes that outer count. Use seconds, m/s and meters. It chooses the
smallest count from 1 to 256 for which the rounded f32 step duration
is in [1e-6, 1] seconds and duration × speed_bound fits max_travel.
It returns None on nonfinite input, negative speed, nonpositive budget
or no legal count. Decide explicitly whether to split time further or
reject the frame. A large count can be expensive for the whole world.

Supply a bound on **relative** motion over the interval. Include changes
from acceleration and impulses and any angular surface speed, for example
|ω| × radius for a rotating shape. A velocity sample alone cannot bound
future motion. This function does no collision testing and leaves CCD,
solver settings and stepping to the application. See the [moving wall
replay](../../examples/physics/character/ENDURANCE.md) for a measured
comparison of outer counts and internal CCD subdivisions.

`physics.impact_split(seconds, fraction, status)` converts a normalized
cast time into `before` and `after` seconds for two legal step calls.
Pass the earliest relevant hit from `sweep_moving` or `cast_hull`.
Only Converged hits strictly inside an interval of at most one second
are accepted. Invalid or nonfinite input and pieces shorter than 1 µs
return None. Initial contact or a failed cast needs a caller decision.
The helper is pure. It does not verify the path, advance a world or
schedule a response.

If splitting, submit intermediate kinematic targets for each call,
collect events before the next call overwrites them and account for the
extra world frames. Consider other bodies, joints and scripts affected
by changing the schedule. See [the arrival experiment](../../examples/physics/character/ENDURANCE.md#splitting-at-a-predicted-arrival)
for an optional three-call schedule and its tradeoffs.

`activation`, `sleep`, `wake` and `set_auto_sleep` operate on dynamic bodies.
Sleep zeros linear and angular velocity. Forces, impulses, motors and
contacts can wake bodies. Changing automatic sleep wakes the body and
selects Rapier's default thresholds or disables automatic sleep. Check
`activation(body)` for both flags. Fixed, kinematic and stale handles
return None for this query and false for the operations.

Use `w.activations_into(bodies,mut out)` with an output slice of
`Option<Activation>` for repeated reads. It writes in input order, including
duplicates. Dead, foreign and non-dynamic bodies yield None in their own
slots. A short buffer or dead world returns false without writing. A longer
buffer retains its unused tail. Both read APIs leave sleeping state and
modification tracking untouched. The packet reads up to eight statuses
per call after a world check. See [wake latency](../../examples/physics/endurance/#wake-latency)
for measurements. The caller still decides when to issue sleep and wake.

## Unilateral ropes

```blood
let j = w.attach_rope(support,load,physics.RopeJoint { maximum_length:2.0 }).get()?
let remaining = w.rope_info(j).get()?.slack
let changed = w.set_rope_length(j,2.25)
```

Rapier 0.22.0 `src/dynamics/joint/rope_joint.rs` limits the distance
between two anchors using a coupled linear limit. The bodies can move
closer freely. To start with slack, choose a maximum length greater than
the initial anchor separation. No motor, rope mass, links, wrapping or
collision geometry are added. Specify two distinct live bodies with at
least one dynamic. Either endpoint may be the support. Local offsets
`left_anchor` and `right_anchor` default to zero. Mutual contacts are off
unless `contacts:true`.

- Maximum length is in [1e-6, 1e6] meters. `set_rope_length` wakes
  the bodies on success and leaves positions alone until the next step.
  Shortening can introduce a large position correction. Applications
  choose the timing and rate of any length changes.
- `coordinate` reads the current distance. `rope_info` reports the
  endpoints, configuration, distance and signed slack (maximum minus
  distance). Negative slack measures stretch. Geometric slack alone
  does not indicate force. `joint_impulses.limit` is the last solver
  row value and can be zero even in a frame that arrested a falling body.
- Axis motors, axis limits and spring tuning reject ropes. Use `detach`
  to release the constraint. Removing either endpoint invalidates it.
  Checkpoints and same-build disk saves include ropes. Remap handles
  via `restored_joint` or `joint_at`. `joint_info` returns a Rope link
  for [BPSC 4](GRAPH.md#version-4-spring-and-rope-links) reconstruction.

The [Blood fixture](../../examples/physics/rope.blood) and its
[analytic checks](../../examples/physics/rope.py) exercise one meter
of slack under 10 m/s² gravity. A fixed support gives a theoretical
catch at √0.2 seconds. A support rising at 1 m/s gives (√21 − 1)/10
seconds. The first velocity change falls within 1.1 frames of each
prediction. Momentum balance over the settled half second gives 20 N
for the 2 kg load. With gravity off, the free 1 and 2 kg bodies catch
at 1/3 second, share −2 m/s and lose 3 J. Paying out rope leaves them
coasting together. The fixture saves after extending the limit, then
compares resumed motion including a second length edit.

A separate 2 m swing starts horizontal at rest with 20 J/kg relative
to the ideal bottom. These are sampled errors at default settings.

| Hz | Peak swing stretch (mm) | Energy lost in 2 s (J/kg) | Rising support speed error (m/s), 1 / 4 substeps |
|---:|---:|---:|---:|
| 30 | 0.679 | 1.025 | 0.250 / 0.0625 |
| 60 | 0.172 | 0.523 | 0.125 / 0.0313 |
| 120 | 0.043 | 0.264 | 0.0625 / 0.0156 |
| 240 | 0.011 | 0.133 | 0.0313 / 0.0078 |

With a velocity-kinematic support, the reported load velocity lagged
the prescribed 1 m/s even while separation stayed nearly constant.
Four caller-selected substeps reduced the discrepancy. Check actual
positions when estimating travel. Stretch, numerical loss and catch
timing depend on the solver settings and motion.

## Radial springs

```blood
let law = physics.Spring { rest_length:2.0,stiffness:72.0,damping:6.0,maximum_force:1000.0 }
let j = w.attach_spring(support,load,physics.SpringJoint { spring:law }).get()?
let separation = w.coordinate(j).get()?
let tuned = w.set_spring(j,physics.Spring { rest_length:3.0,stiffness:100.0,damping:10.0,maximum_force:4.0 })
```

Rapier 0.22.0 `src/dynamics/joint/spring_joint.rs` supplies the
force-based coupled linear motor. The force acts along the current line
between anchors in both compression and extension. A spring permits
sideways travel and rotation. Start with distinct anchor positions.
At coincidence the solver has no radial direction. Integration is
implicit and adds numerical damping even with zero authored damping.

- Supply two distinct live bodies. **The second must be dynamic**.
  Put a fixed or kinematic support first. The pinned one-body solver
  calls `GenericJoint::flip` with a nondynamic second body, which
  negates the radial target position. The adapter rejects this order.
- Optional `left_anchor` and `right_anchor` are body-local positions
  in meters, defaulting to the two origins. Set `contacts:true` to allow
  mutual collision. Rest length (m), stiffness (N/m) and maximum force
  (N) are each in [1e-6, 1e6]. Damping (N·s/m) is in [0, 1e6].
- `coordinate` returns actual separation in meters. `set_spring` updates
  all four parameters, preserves anchors and wakes both endpoints.
  Invalid edits return false before waking. Retuning can add energy.
  Axis limits and `set_motor` reject springs. `joint_impulses` exposes
  the cached radial motor row. Its value is not a force measurement.
- Use `spring_info` to read the two handles and current configuration.
  `joint_info` returns a Spring link for portable reconstruction with
  [BPSC 4](GRAPH.md#version-4-spring-and-rope-links).
  Checkpoints and same-build solver saves retain the spring using existing
  Rapier fields. Use `restored_joint` or `joint_at` in the new world.
  Detaching or removing an endpoint invalidates the joint.

The [oscillator](../../examples/physics/spring.blood) starts stretched
against a fixed support or compressed between equal free masses.
The [reference](../../examples/physics/spring.py) uses the continuous
damped solution with reduced masses 2 and 1 kg. At 120 Hz over two
seconds, maximum length errors were 9.07 and 9.68 mm. After retuning,
the fixture checks the saturated 4 N force from measured momentum change
for 60 ticks, replaying a same-host disk save. These tolerances apply
to the fixture and depend on timestep and tuning.

## Hinges and sliders

`w.attach_axis(a, b, AxisJoint { ... })` joins two distinct live bodies,
at least one dynamic. Anchors are local positions. The same nonzero axis
is normalized in both local frames. Align the starting frames accordingly.
Connected bodies default to no mutual contacts. Set contacts to true to
allow them. Removing either body invalidates its attached joints.

`w.coordinate(joint)` returns a signed hinge angle in radians (wrapped
at ±π) or slider displacement in meters along the first body's joint axis.
`set_limits` accepts an ordered interval, within ±π for hinges. Limits
use iterative constraints and may have small errors. Use `clear_limits`
to remove them. `set_motor` takes Off, Velocity (speed, positive gain) or
Position (target, positive stiffness, nonnegative damping). Both active
modes require a positive maximum torque in N·m or force in N. Speeds are
rad/s or m/s and position targets use the coordinate units. Rapier's
default acceleration-based motor model applies. Inputs must be finite
and bounded by 1e6 in magnitude. Valid changes wake both endpoints.
Fixed and spherical joints reject these single-axis operations.

`w.joint_info(joint)` returns an owned JointInfo with first and second
body handles in attachment order and a Link using the same variants as
SceneGraph. Fixed and spherical links carry both local anchors. Axis links
also report the normalized axis, contact setting, optional limits and
current motor parameters. Read `coordinate` separately for actual travel.
After restoring a checkpoint, remap the joint before querying. The
returned bodies belong to the restored world. Foreign or detached joints
return None. A Link contains configuration only. It excludes warm-start
impulses and application keys.

[The rig example](../../examples/physics/rig.blood) drives a hinge and linear
stage through two reversals, saves both and checks the resumed coordinates.
Linux and Chromium run the same Blood function. Play or scrub the 180
recorded frames in the browser. The display clock never advances physics.

## Geometry and material

- Use Ball, Box or CapsuleY (radius plus half the vertical segment). Convex
  accepts 4–4096 local points and builds a solid hull with Parry. Compound
  accepts up to 1024 local balls, boxes, oriented boxes and capsules.
  OrientedBox and Capsule normalize a nonzero xyzw quaternion. Rotate
  the capsule from its local Y axis. Overlapping parts
  contribute independently to mass.
- Mesh and Heightfield are fixed terrain. Use zero-based vertex indices for
  nondegenerate triangles. Heights are row-major with at least two rows
  along Z and two columns along X. Scale sets total X/Z spans centered on
  the body and multiplies Y samples. Mesh vertices, triangles and height
  samples are limited to 1,048,576 each. Construction copies input through
  a scalar staging buffer. A failed upload retains at most one partial
  buffer until the next add or close. No Blood memory is borrowed afterward.
- Set Material friction in [0,100] and restitution in [0,1]. Defaults
  are 0.5 and 0 respectively. Choose Density in kg/m³ (default 1) or
  Kilograms for explicit mass in [1e-6,1e6]. Read the resulting mass with
  `w.mass(body)`. See [the cross-target fixture](../../examples/physics/geometry.blood).
- `filtered_ray`, `filtered_overlap_ball` and `filtered_sweep_ball` take a
  Filter with query membership and mask, sensor inclusion and an optional
  excluded body. Both directions of the membership test must pass. A stale
  exclusion invalidates the query. Rays return world-space normals. For
  rays starting inside, use the zero distance and ignore the normal.

## Multiple colliders and contacts

`w.add_collider(body, attachment)` adds an independent shape with a local
offset, normalized xyzw rotation, material, sensor flag and collision
groups. Child density may be zero for massless probes. Removing a child
recomputes mass and invalidates its handle. The primary collider stays
until the body is removed. `w.collider(body)` describes that primary shape.
Use `w.collider_info(handle)` for any collider. Use `collider_at(body, 0)`
for the primary handle. Later ordinals can change on removal. Reacquire
handles from the restored body after a checkpoint or disk load.

Ray and sweep hits include the collider handle. Sweeps report each
collider, ordered by travel distance, body creation and collider token.
`overlap` returns distinct bodies. `overlap_colliders` returns all hits.
Transitions are per collider pair with left/right handles corresponding
to first/second bodies. One body pair can generate multiple transitions.
For matching bodies the event order uses collider tokens, then Rapier
emission order. `pair` gives solid contact priority over sensor overlap.

`w.contacts(left, right)` returns owned solver points grouped by manifold
index, world-space positions, normals directed from left to right,
signed separation and effective friction and restitution. Negative
separation means penetration. The last solved state can differ from a
newly teleported pose. A sensor or a separated pair returns an empty
vector. An invalid handle returns None. See
[the shared fixture](../../examples/physics/contacts.blood).

`w.contact_motion(left, right)` adds both bodies’ **current** rigid
velocities at each of those points, including angular motion. For
`relative = second_velocity - first_velocity`, separation speed is
`dot(relative, normal)` (positive apart) and slip is the remaining
tangential vector. Reversing the pair reverses slip and preserves the
scalar speed. These velocities exclude conveyor policy. Read immediately
after stepping for consistent timing. Editing velocities changes the
readback while the manifold remains from the last step.

## Reusing collider geometry

`world.store_shape(shape)` builds one immutable Rapier shape and returns
a ShapeResource. Use `.Shared { resource }` in a Description or Attachment
to share its allocation. Each collider keeps independent material, groups,
sensor flag and pose. `local_bounds(resource)` returns the untransformed
AABB. `stored_shapes()` counts live resource handles, up to 4096 per world.
This is an explicit cache. Separate calls allocate separate entries. A
stored mesh or heightfield still requires a fixed body. Nested Shared
resources are rejected. See [geometry.blood](../../examples/physics/geometry.blood).

`release_shape(resource)` invalidates the handle immediately. Live colliders
retain the allocation until their final reference is dropped. Removing a
collider leaves the cache entry available. Closing the world drops its
entries. Checkpoints and disk saves preserve attached geometry, but restored
worlds start with empty resource maps. Keep original shape descriptions for
portable graphs. The Shared variant is runtime-only. Applications matching
every Shape variant must include it.

### Publish or replace a set of bodies

See the [two-tile application](../../examples/physics/regions/) for coordinated
navigation activation, body and collider mapping, and rejection checks.

Use `World.publish_instances` between steps for 1–4096 placements of one
stored collider. Each placement creates a new body. Supply `replace` on
any entry to retire one whole body at the same time. Here one tile is
replaced and a neighboring tile is added.

```blood
let template = physics.InstanceTemplate {
    shape:tile_shape,motion:.Fixed,membership:1
}
let active = world.publish_instances(template,[
    physics.Placement { position:physics.Vector {},replace:.Some(old_tile) },
    physics.Placement { position:physics.Vector { x:2.0 } }
]).get()?
```

The result follows placement order. Each body starts with identity
rotation and zero velocities. Motion type, material (including mass
policy), sensor flag, CCD and collision groups are common to the batch.
The shared resource must be live in this world. Terrain requires fixed
motion. Use separate calls for different templates.

The adapter stages up to four placements per foreign call and validates
the entire request on the owning thread. Invalid positions, stale or
duplicate replacements, foreign handles, invalid material, unavailable
geometry or ID exhaustion return None before removing or inserting any
body. Each successful call reserves fresh IDs, retires the selected bodies
in input order, then inserts all placements. No simulation step or
callback occurs inside publication. Allocation failure is outside the
recoverable API. Multiple calls are separate transactions.

**Replacement invalidates every old body and collider handle selected,
plus attached joints and contact overrides.** No velocity, extra mass,
child collider, pending target or other body state carries over. Use
`replace_shape` for identity-preserving geometry changes. Keep separate
moving bodies outside the replacement list. Queries immediately see
new geometry. The next successful step can produce exits for old
identities and entries for new ones, even at identical positions.

The [stream fixture](../../examples/physics/stream.blood) replaces five
boxes 1024 times under a moving ball and sensor. It checks ray and overlap
visibility before each step, stale identities, and two exits and two starts
per step. Scalar and batch paths compare all 4096 trace values across
Linux and Chromium. The separate benchmark creates 1024 fixed tiles and
1024 falling balls, replaces the tiles, performs one ray query and releases
the resource handles. Setup includes world creation and caller-side list
construction. The scalar path uses checked batch removal and individual
insertions. Simulation measures eight 60 Hz steps plus a final count of
1024 contacts. Closing the world is outside both timings.

The isolated kit run below used one warm-up and seven measured samples,
alternating order. Entries are median milliseconds.

| Host | Scalar setup | Batch setup | Eight steps after scalar setup | Eight steps after batch setup |
|---|---:|---:|---:|---:|
| Linux | 1.85 | 1.52 | 12.29 | 12.59 |
| Chromium | 2.20 | 2.20 | 14.00 | 14.40 |

Setup was tied in this browser run. Choose publication for checked
replacement semantics. The fixture showed no simulation speedup.

### Unload bodies between steps

Keep a list of body handles for each application-defined region. Call
`world.remove_bodies(region)` to retire 1–4096 distinct live bodies in
caller order. The slice can mix body types. Empty, oversized, stale,
foreign or duplicate input returns false before removing anything.
A list larger than the limit needs separate calls, each with its own
validation. For streaming, keep shared resources for the next load or
release them explicitly. The SDK chooses no regions, timing or thresholds.

The wrapper sends up to eight IDs per call. The final packet validates
the full list and performs the removals on the owning thread. Attached
joints and pair rules are cleaned up in one pass per registry. The
scalar path checks the whole joint registry per body and the rule table
per collider. Once removal returns, old body, collider and attached
joint handles are stale. Unrelated handles remain valid. Reusing the
same shape and position creates new identities.

- Rays, sweeps and overlaps observe changes immediately. Group mutations
  together before querying to avoid repeated query pipeline rebuilds.
- The solved contact graph omits removed endpoints and gains new pairs
  after stepping. Reading events still returns the last successful step.
  Rapier reports removal exits on the next step. The world holds removed
  identities until that step, so delaying it across many loads costs memory.
- Exact saves preserve pending removal information. Save application
  membership separately and remap handles after restore.

[The streaming example](../../examples/physics/stream.blood) retires
17 shared boxes and reloads them before each of 32 steps. It checks
the empty interval, new hits, sensor generations and event ordering.
[The measurement](../../examples/physics/stream.py) times full cycles
including world creation, shared boxes, one dynamic probe, rope and
contact override per box, removal of the fixed endpoints, one overlap
and world close. It excludes simulation. After a warm-up, the host
alternates scalar and batch order for nine measured samples. The
[isolated kit check](../../examples/physics/recipe_kit.sh) builds and
runs this same consumer. Use `--web` to include Chromium.

One isolated Linux kit run measured the following median cycle times
in milliseconds. The paired native and browser test also checked all
128 trace values for exact equality between scalar and batch results.

| Tiles | Native scalar | Native batch | Chromium scalar | Chromium batch |
|---:|---:|---:|---:|---:|
| 64 | 0.102 | 0.099 | 0.250 | 0.213 |
| 512 | 1.487 | 0.965 | 4.000 | 1.300 |
| 1024 | 4.074 | 1.956 | 13.800 | 2.700 |

The small native case was close to a tie. Timings vary with machine
load, joint connectivity and the number of contact rules. No threshold
or automatic batching policy is built into the SDK.

### Assemble and cast stored convex pieces

```blood
let wedge = w.store_shape(.Convex { points:move vertices }).get()?
let rails = w.store_compound([
    physics.ShapeInstance { resource:wedge,position:physics.Vector { x:-2.0 } },
    physics.ShapeInstance { resource:wedge,position:physics.Vector { x:2.0 },
        rotation:physics.Rotation { x:0.0,y:1.0,z:0.0,w:0.0 } }
]).get()?
let released = w.release_shape(wedge)
let hits = w.cast_compound(rails,physics.Path {
    origin:physics.Vector { y:2.0 },delta:physics.Vector { y:-4.0 }
},physics.Filter {}).get()?
```

Pass 1–1024 same-world balls, boxes, capsules or convex hull resources.
Each child rotates about its authored origin, then translates in the
compound frame. Quaternions are normalized. Invalid transforms, nested
compounds, terrain and stale resources fail without publishing a shape.
Repeated references share immutable geometry. Release the sources after
assembly if desired. The resulting ShapeResource supports the usual
attachment, replacement and release APIs. The resource is world-local.
Keep original vertices and poses for reconstruction. BPSC does not encode
resource handles or convex parts inside a compound.

`cast_compound` accepts either an assembled resource or a stored primitive
compound. It composes the path rotation with the child pose, queries the
swept AABB of each part and calls Parry on the filtered candidates at
their current poses. Supply a nonzero linear displacement and zero spin.
This does not predict target motion. One earliest hit per target collider
is returned in fraction, body and collider order. Exact ties on the same
target choose the lowest zero-based moving `part` ordinal. Read `impact`
for the fraction, status, normal and world-space witnesses. An empty
vector means a miss. Invalid inputs, unsupported pairs and unresolved
solver results return None. Treat None as unknown clearance.

All parts share one material, filter and sensor setting. Overlapping
parts contribute independently to mass. Use multiple colliders for
per-part settings. For a single compound the adapter sums rotated child
tensors about their combined center using
`I_child + m (|r|² Identity − r rᵀ)`. Parry 0.17.6 uses a plus sign for
the outer product in `src/mass_properties/mass_properties.rs`, which
inflated the rail-axis moment from about 0.153 to 11.26 kg·m² in this
fixture. The adapter supplies the corrected tensor to Rapier on creation
and edits, including existing primitive compounds. This correction does
not change how Rapier subsequently combines separate colliders or extra
mass contributions. Those offsets can still exhibit the upstream error. For independently
authored colliders see [baking inertia](#baking-inertia).

[The two-rail fixture](../../examples/physics/compound.blood) uses the same
six-point prism twice. A centered downward sweep misses a ball in the
opening. The filled hull hits at 0.475 of the path. Moving the assembly
1.5 m sideways gives a hit on part 1 at 0.474995. Swapping the hull for
the rails at 4 kg/m³ leaves the handle intact and changes 8 kg to 2 kg.
The measured smallest principal moment is 0.15223 kg·m² versus 11/72
analytically. An X torque impulse of 11/72 N·m·s yields 1.0035 rad/s
versus the ideal 1.0. The [host test](../../examples/physics/compound.py)
also checks 120 steps for three vertically constrained balls. Their final
heights over the gap, wedge and full hull were −2.915, 0.889 and 1.099 m.
All 375 measurements agreed between Linux x86-64 and Chromium 156 in
this run, including checkpoint replay checks on each host.

### Replace an attached shape

```blood
let c = world.collider_at(body,0).get()?
let small = world.store_shape(.Ball { radius:0.1 }).get()?
let changed = world.replace_shape(c,small)
let released = world.release_shape(small)
```

Call between steps on the world's owning thread. Pass a live primary or
child collider and a stored geometry handle from the same world. Stale
and foreign handles fail before mutation. Triangle meshes and heightfields
require fixed owners. The caller chooses when the replacement is safe.
Growth can introduce penetration. The edit is instantaneous and does
not sweep an expanding or shrinking volume.

- The collider retains its identity, ordinal, body-local pose, material,
  groups, contact rules and sensor setting. Other instances sharing the
  old geometry are untouched. The attached reference keeps the replacement
  alive after release.
- Bounds and spatial queries see the replacement immediately. Contact
  manifolds, pair status and events describe the last solved step until
  the next successful step. An uninterrupted overlap keeps the same pair
  key. A separation caused by the new geometry ends the pair without a
  removal flag. Several edits before a step can hide intermediate overlaps.
- The owner wakes. Mass and inertia are recomputed immediately. Density
  follows the new volume. Explicit kilograms stay fixed. Velocities are
  retained, so momentum and kinetic energy may change. Handle any desired
  compensation in the application.
- Save and restore preserve the attached geometry. Reacquire the body
  and collider in the new world and store new resources for future edits.

On the next successful step, the adapter rebuilds cached solid contact
pairs incident to edited geometry. Rapier 0.22 clears the workspace but
Parry 0.17.6 can still reuse points from the previous box. The adapter
uses Rapier's public graph change handler to transfer pairs to the
intersection graph and back before solving. Sensor state is restored
before any query or step. This discards warm starts on affected pairs.
An internal stop followed by the matching first start is suppressed.
A real separation still produces an end. Existing sensor intersections
and unrelated solid contacts retain their history.

Rapier 0.22 records minimum CCD thickness and maximum angular reach in
`RigidBodyColliders::attach_collider`. Calling `Collider::set_shape`
alone left a downsized sphere with the old activation threshold in
[the regression fixture](../../examples/physics/reshape.blood). A
10 m radius became 0.01 m at x = −0.1 m before the first step. Moving at
10 m/s over 20 ms carried the sphere to +0.1 m across a 2 mm wall.
For a thinner or farther-reaching shape on a moving body, the adapter
refreshes these bounds by reattaching through a temporary Rapier parent
within the call. It restores the original slot order before returning.
This works when CCD is enabled later too. The extrema can remain more
conservative than a fresh build, increasing CCD work. The fixture checks
the sphere stays on the approach side with CCD, including on checkpoint
restore. Other speeds, rotations and timesteps need their own validation.

The [ballast driver](../../examples/physics/ballast.py) also swaps an
offset child between 1 m and 6 m depth at unit density. The xy section
stays constant so the same analytical z-axis impulse check applies.
For 256 alternating geometry edits and steps, medians were 0.90 ms in
place versus 1.10 ms rebuilding the child on x86-64 Linux and 1.10 ms
versus 1.50 ms in Chromium. Both use stored geometry. See the mass
comparison below for timing methodology and commands.

### Optional replacement clearance

Use a plan to inspect the proposed geometry before applying it. The
following policy ignores sensors and siblings on the same body.

```blood
let p = world.plan_shape(collider,resource).get()?
let options = physics.Clearance { filter:physics.Filter { sensors:false } }
let blockers = world.shape_blockers(p,options).get()?
// Inspect blockers here. Movement since inspection can change the answer.
let applied = world.replace_if_clear(p,options).get()?
```

- `shape_clear(plan, options)` returns `.Some(true)` for no matching
  overlap, `.Some(false)` for a blocker and `.None` for invalid input.
  `shape_blockers` returns all matching collider handles sorted by body
  creation order and then collider token. An empty list means clear.
- `replace_if_clear` checks again and applies in one solver call.
  Only `.Some(true)` changes the shape. A blocked plan remains usable.
  For intentional overlap, call the unconditional `replace_shape` directly.
- A plan identifies the owner, collider generation, geometry revision
  and stored replacement. Every successful geometry change invalidates
  other plans for that collider, even a change back to its prior shape.
  Removing a collider or releasing its proposed resource also invalidates
  the plan. Plans hold no resource references. After checkpoint or disk
  restore, rebind the collider, store the resource again and make a new
  plan. The new world's handles are distinct.
- Every check samples the current world pose, including the collider's
  rotation and offset. Movement leaves plans valid. A queued kinematic
  target takes effect only when stepped. The query uses the proposed
  AABB to find candidates, then Parry intersection tests. This tests
  overlap **at that instant** with no extra margin or sweep. Precision
  near touching depends on the shapes and floating-point arithmetic.
- `Clearance {}` includes sensors and uses the default all-groups
  `Filter`. Supply the query membership and mask explicitly to restrict
  collision groups. Solver masks and contact hooks do not choose blockers.
  The replaced collider is always skipped. Set `include_siblings:true`
  to include other colliders on its body. The optional `filter.exclude`
  skips an entire body. A stale exclusion invalidates the check.
- `shape_clear_many(plans, options)` returns independent optional verdicts
  in input order, including duplicate and stale entries. Four checks
  share one foreign call. The batch has no reservation semantics. Two
  independently clear proposals can conflict once the first is applied.
  Use guarded replacements in caller-selected order to handle that case.

[The replay](../../examples/physics/clearance.blood) moves an obstacle
from 1 mm outside to 1 mm inside a rotated proposal and repeats from
a checkpoint. It also checks a corner AABB false positive, sibling
and sensor policies, stale exclusions and intentional overlap.
Run `examples/physics/verify.sh --web` followed by
`CHROMIUM=/usr/bin/chromium python3 examples/physics/browser_test.py`.

[The timing driver](../../examples/physics/clearance.py) measures complete
consumer calls, including world setup, 32 passes on a stationary crowd,
verdict checks and cleanup. One third of proposed balls are blocked.
Each entry is the median of ten calls after two warmups on one Linux host.

| Plans per pass | Native scalar | Native batch | Chromium scalar | Chromium batch |
| ---: | ---: | ---: | ---: | ---: |
| 50 | 0.20 ms | 0.21 ms | 0.60 ms | 0.60 ms |
| 500 | 3.88 ms | 3.84 ms | 6.40 ms | 6.05 ms |

Batching reduces foreign calls from 500 to 125 per large pass. The
measured times were close and included vector allocation in the batch
path. Choose according to the consumer's data layout and profile locally.

## Spatial queries and application-defined geometry

`world.collider_poses(filter)` copies filtered collider transforms and bounds
in body creation order, then collider token order. Child positions and
rotations are in world space. The backend gathers once and packs eight
scalar reads per row. The [tilt table](../../examples/physics/table.blood)
uses these poses for rendering and draws the platform AABB for debugging.

`world.candidates(bounds, filter)` uses the Rapier query tree and tests
inclusive AABB intersections, including a point-sized box. Inverted,
nonfinite or out-of-range bounds fail. `world.select(bounds, filter,
context, accepts)` runs a Blood predicate on the copied candidates in
the same order. Give custom geometry a conservative proxy, for example a
box sensor, then implement the exact test in the predicate. The example
rejects a point inside a box but outside its inscribed octahedron.
Sensors can generate events. Use a separate query world if those events
are unwanted. This API does not add custom collision response to Rapier.

## Inspect active contacts

Call `world.contact_graph(physics.GraphQuery {})` after a step to
enumerate active collider pairs, including pairs that persisted without
a new event. Read `events()` separately for transient begin/end changes.

```blood
let query = physics.GraphQuery { incident:.Some(selected),sensors:false,limit:64 }
let graph = world.contact_graph(query).get()?
for edge in graph.edges {
    let points = world.contacts(edge.left,edge.right).get()?
    // Project the contact points and normals into the application's view.
}
```

- The query defaults to all live colliders, sensors included, with a
  4096-edge limit. An incident collider restricts the traversal to its
  neighbors in Rapier. A stale or foreign incident handle, closed world
  or limit over 65536 returns `.None`. Limit zero counts only.
- The result owns its rows. `frame` follows `World.frame()`. `total` counts
  matching active pairs before truncation. `truncated` indicates an
  incomplete list. A bounded heap retains the first pairs in ascending
  `(PairKey.low, PairKey.high)` order. Its scratch capacity can be reused
  across calls. Smaller limits bound readback and sorting work. Counting
  still visits the relevant narrow-phase graph.
- Each row gives the two collider handles, lower token first. Match
  `edge.key()` to `transition.key()` even if the event has the opposite
  orientation. `points` counts solver points across manifolds.
  `cached_impulse` uses the same N·s scalar as `cached_normal_impulse`.
  It is a solver cache sample. Avoid inferring force or summing samples
  as accumulated impulse. Sensor rows report zero points and impulse.
- Take a snapshot before editing the world. Removed endpoints are
  skipped immediately. Other changes to geometry, poses or filters
  can leave the last solved contacts out of date until the next step.
  Exact restores retain pair keys but change body handles and reset
  the frame counter. Rebind selected colliders before querying again.

### Contact inspector

Run `examples/physics/verify.sh --web` and
`CHROMIUM=/usr/bin/chromium python3 examples/physics/browser_test.py`.
Serve the generated web directory as above and open `network.html`.
Pick a box to isolate its contacts, toggle sensors or limit readback.

[The Blood fixture](../../examples/physics/network.blood) lets 96 boxes
settle vertically for 120 steps at 120 Hz. The 12 stacks have increasing
mass per box and locks on horizontal translation and rotation. The
inspector projects Rapier wireframes, marks two sensor bands and draws
one normal from the first solver point per solid pair. Arrow length
uses the pair's cached impulse with a visual cap. The table lists the
actual value. Only this fresh fixture uses small slot tokens as display
numbers. Preserve full 64-bit keys in a general consumer.

[The test](../../examples/physics/network.py) checks the 96 solid and
24 sensor pairs against the stack layout, compares rows with per-pair
solver reads, checks sampled points within 3 mm of the projected lower
faces and compares Linux and Chromium dumps to 1e-5. Repeated reads
must match exactly within a host.

The native run writes the complete ordered edge dump to
`backends/physics-rapier/target/network.json`. The browser test also
selects a collider, hides sensors and checks truncation and reset.

![Contact inspector in Chromium](../../examples/physics/evidence/network.png)

| Median per read | Native Linux | Chromium |
| --- | ---: | ---: |
| Enumerate 99 bodies and scan 4,851 pairs | 308 µs | 345 µs |
| Graph, 120 edges | 8.56 µs | 9.50 µs |
| Graph, first 16 edges plus total | 2.51 µs | 3.40 µs |
| Incident on box 14, three edges | 0.46 µs | 0.35 µs |

These measurements include the host call and Blood readback on a
settled world. They exclude stepping, detailed point reads, wireframes
and drawing. The baseline counts body pairs using `World.pair`. It gives
the same count here because each body has one collider. Each timing is
the median of ten batches after two warmups, using 20, 200, 500 and
2000 reads per batch respectively to reduce timer quantization.

## Bounded contact timeline

See the [268-body endurance fixture](../../examples/physics/endurance/) for mixed-cadence capture, restore checks and timing. Pair tracking binary-searches each retained sorted graph prefix and scans events in substep order.

Create a timeline on the thread that owns the world. Capture a baseline
if useful, then record once after each successful outer step **before**
removing bodies or making other edits.

```blood
let history = world.timeline(physics.HistoryLimits { frames:60,edges:256,events:128 }).get()?
let baseline = history.record(world).get()?
if !world.step(0.1,16) { return false }
let info = history.record(world).get()?
let track = history.track(a.pair_key(b))
```

The application owns the history and decides when to capture. There is
no automatic per-step recording. Each frame combines the active graph
and the ordered transition prefix from the same step. The ring stores
1–4096 frames. Each per-frame limit can be zero through 65536. The
product of capacity and the sum of both limits cannot exceed 1,048,576
rows. Defaults are 120 frames and 512 entries per stream. These limits
bound history storage. The solver still collects its own step events.

- `record` returns `.None` without advancing the ring on duplicate reads,
  closed or foreign worlds or a failed graph read. Frame zero is valid
  once. A rejected step leaves the frame counter unchanged.
- `FrameInfo.skipped` counts uncaptured steps since the previous record
  or since frame zero. `evicted` counts cumulative overwrites as of
  that record. `missing_events` and `missing_edges` give exact counts
  omitted by the two limits. They cannot count events on skipped steps.
- `read(i)` returns an owned frame copy in oldest-first retained order.
  Read `len()` for the retained count. Copies survive overwrites and
  world closure. Stored handles may already be stale. Use generation-aware
  `Transition.key()`, `ContactEdge.key()` or `a.pair_key(b)` for identity.
- `track(key)` scans the retained window for one pair. First and last
  sightings include both graph evidence and events, including an end
  after removal. Active frame counts include only observed active edges.
  An absent edge in a truncated graph gives `.None` for activity.
  Counts and first/last zero-based substeps describe retained events.
  Read the underlying frame for every ordered transition.
- Sustained contact requires consecutive known active endpoints and a
  complete current stream with no transition for that pair. A transient
  requires both begin and end, a complete event stream and known final
  separation. A mismatch flags an impossible transition from a known
  prior state or disagreement with the observed final state. For example,
  removing a collider before recording can hide an edge one step before
  the delayed end event. Skipped steps break continuity. Missing history
  is never reconstructed.
- Checkpoints do not capture this application-owned ring. Start another
  on the restored world. Record the restored frame-zero graph to establish
  existing contacts without inventing begin events. Compare keys only
  within the same lineage and include the caller's restore offset when
  aligning frame counters.

### Inspect a transient crossing

Open `timeline.html` from the physics lab after building the web example.
[The fixture](../../examples/physics/timeline.blood) moves 48 balls at
10 m/s across a floor and two sensor bands, taking eight 100 ms steps
with 16 substeps each. At step four, 48 begins and 48 ends are absent
from the final graph. The first ball crosses at substeps 5 and 10.
At step five, the wide sensor is removed and replaced in the same slot.
Generation 0 ends and generation 1 begins independently.

![Chromium contact timeline](../../examples/physics/evidence/timeline.png)

[The test](../../examples/physics/timeline.py) compares integer rows
exactly across repeated Linux and Chromium runs. Skipping step four
loses the crossing. The capped run evicts three frames and omits 91
edges and 93 events at step four. Restoring step three retains 96 active
pairs in the baseline. All four tracked pairs and global counts match
the uninterrupted suffix after adjusting the counter.

At frozen step four, allocating a one-frame timeline, reading 96 edges
and 96 transitions and dropping the result measured 10.3–12.0 µs on
Linux and 14.0 µs in Chromium. The test takes ten timed batches of 100
captures after two warmups, reporting median time per capture. End-to-end
Chromium medians were 11.55 ms without recording and 11.65 ms with the
baseline plus eight recorded frames. Native end-to-end differences varied
in sign across runs. These timings exclude track extraction and rendering.

## Interactions and result ordering

- Dynamic bodies accept center-of-mass impulses (N·s) and additive forces
  (N) in world coordinates. Forces persist until `clear_forces`. Both wake
  the body. Use the same component bounds as velocities.
- `attach` joins distinct bodies, at least one dynamic. Specify anchors in
  local coordinates. Fixed joints align body frames and spherical joints
  allow rotation. Detaching or removing either body invalidates the joint.
- `events()` returns a copy of all begin/end transitions in the last
  successful step, including sensors. It returns an empty vector for a
  closed world. Substeps are zero-based. Pairs put the older body first.
  Ordering is by substep, then the two creation orders, then Rapier emission
  order for repeated transitions of one pair. Removing a touching body
  emits its end event on the next step with the old, now invalid handle.
  Saving between removal and that step preserves creation order and gives
  all removed colliders of one body the same invalid owner in the copy.
  Detached children of a surviving body use its new live handle.
- `transition.key()` is an ordered pair of collider slot/generation tokens.
  It survives removal of both bodies and exact restores within a simulation
  lineage. It identifies the pair, so a later recontact uses the same key.
  Keep separate maps for unrelated worlds and branches. Never treat the key
  as a live handle or a portable application identifier.
- `w.frame()` counts successful outer steps. Zero means new, restored or
  closed. A rejected step retains the previous frame and events. Read after
  every step and use the frame plus event ordinal for deduplication in that
  world. A gap indicates overwritten history. The SDK stores one frame only.
  The counter rejects overflow. Worlds and checkpoints are thread-affine.
  Independent WASM instances have separate handle spaces.
- `overlap_ball` returns all bodies in creation order. `sweep_ball` takes
  a displacement longer than 1e-8 m and reports world-space surface normals
  and travel distances, nearest first with creation order breaking ties.
  Both include sensors, use the same masks as rays and return owned results. Invalid inputs return None. A valid miss is
  an empty vector. Use ray_hits or a sweep when ties matter. Single-hit
  ray ties follow Rapier traversal order.

### Pair-specific surface response

Use `w.set_contact_rule(surface, other, ContactRule { friction: 1.1,
restitution: 0.0, surface_velocity: Vector { x: 1.0 } })` to convey an
object along +X. Both arguments are live solid colliders on distinct
bodies. This replaces the combined friction (0–100) and restitution
(0–1) of their solver contacts. The first collider supplies a world-space
surface velocity (m/s, each component within ±1e6), projected onto each
contact plane. Swapping arguments reverses relative motion. Friction,
load and available time determine how closely the other body follows.
Collision and solver masks still apply.

Rapier runs a declarative hook with no foreign callback during the step.
Change rules between steps. Up to 4,096 unordered pairs can have rules
per world. Setting an existing pair replaces its rule. Setting or clearing
wakes both bodies. `w.clear_contact_rule(a,b)` accepts either order and
returns false for an absent rule. Removing either collider drops the rule.
Runtime rules and locks survive local checkpoints. Use [BPSC 3](GRAPH.md) to declare initial pair rules. Reapply locks after graph creation.

### Axis constraints and rendering

`w.set_locks(body, AxisLocks { z: true, rotation_x: true, rotation_y: true })`
constrains a dynamic body to planar motion under solver forces. Setting
locks zeros the selected world velocity components. Explicit pose or
velocity writes can override motion. Read back with `w.locks(body)` or
release with `AxisLocks {}`. For rotating supports, `w.velocity_at(body,
world_point)` combines linear velocity with angular velocity about the
current center of mass.

Capture `previous = w.capture(body).get()?` before stepping. Use
`w.interpolate(body, previous, alpha)` for a render pose from previous
(0) to current (1). The caller pairs samples with bodies and supplies the
fraction. Only position and rotation participate, using linear and
spherical interpolation. This neither advances physics nor checks the
intermediate path for collisions.

### Collision response and event callbacks

Obtain a collider with `w.collider_at(body, 0)` or `add_collider`. Use
`w.set_groups(c, .Collision, groups)` for detection and query visibility.
Use `.Solver` independently for contact impulses. Read either with
`w.groups(c, layer)`. Each side's membership must overlap the other's mask
at the relevant layer. Solver groups default to all bits. A solver mask of
zero leaves discrete contact reports available while disabling their impulses.
For unconditional pass-through, use a sensor or disable collision detection.
CCD motion clamping and joints are separate from the contact impulse solver.
Queries use current collision groups. Pair and transition records change on
the next step. Updating a collider wakes its parent.

`w.fold_events(initial, visit)` copies the latest ordered transitions and
calls a Blood function of type `fn(T, Transition) -> T` for each one. It
clones the initial value and returns the final state. No event is drained.
Use a small accumulator and apply any resulting commands after the fold.
The callback runs outside Rapier and has no solver capability. It cannot
veto a contact during the step.

### Releasing driven links

The [handoff example](../../examples/physics/prepared.blood) drives two
position targets, releases one body, attaches a spherical joint, then
releases the other body and checks their fall against a reporting floor.
`w.release_motion(body)` converts a positive-mass kinematic body to dynamic,
retaining collider and joint handles and its last solved linear and angular
velocity. It cancels any pending target. Fixed, dynamic and stale handles
fail. At least one body must be dynamic when attaching a joint. The example
uses ordinary impulse joints. Bone binding and pose policy belong to the
application.

## Shape queries and debug rendering

Check `hit.status` before interpreting a SweepHit. The same CastStatus
applies to regular, capsule, prepared hull and moving casts. Converged
reports solver convergence within its numerical tolerance. InitialOverlap
can have an ambiguous surface point or normal. OutOfIterations and Failed
indicate approximate results. A missing status from an older adapter is
treated as Failed. Rebuild the backend with the package. Hits remain in
solver order so the application can decide how to handle uncertainty.

Use `w.sweep_moving(center, shape, displacement, targets, filter)` for up to
4096 independently translating bodies at their current poses. Each
Translation specifies a distinct body and its displacement during the
same interval. MovingHit adds a time fraction, zero-based target index
and overlap_only flag to the world-space SweepHit. Results sort by time,
target index and collider token. Equal relative motion within 1e-8 m
uses initial overlap only, with zero point and normal. Invalid input,
including a stale body or empty list, returns None.

For application-defined contact windows and deduplication, see the optional
[swept sensor helper](sensing/README.md) and its interactive scanner.

Use `w.overlap(center, shape, filter)` or
`w.sweep(center, shape, displacement, filter)` with QueryShape.Ball,
Box (axis-aligned half extents), CapsuleY or Convex. Convex queries
rebuild a hull from 4–4096 local points each call. Use the input points
to specify the orientation. The sweep translates without rotating. The sphere convenience
methods use the same pipeline. A conservative swept bounding box selects
candidates from the Rapier query tree. Parry performs the exact shape
tests. Results are sorted after traversal so index order does not affect
ties. Large diagonal sweeps can still visit many candidates.

### Prepared hulls and all-hit rays

[The runnable example](../../examples/physics/prepared.blood) rotates an
off-center hull through a ball, checks both contact witnesses, then exercises
a spherical joint chain and removes its middle link.

Call `w.prepare_hull(points)` once with 4–4096 noncoplanar local points.
Alternatively, call `w.prepare_cast(resource)` on a stored ball, box,
capsule or convex hull to reuse its allocation. Compound shapes, meshes
and heightfields cannot serve as convex probes. Both constructors share
a pool of 4,096 prepared handles per world. Inspect its live count with
`w.prepared_casts()`. Releasing the original ShapeResource leaves the
prepared handle valid. Releasing the handle leaves the resource valid.

Reuse the handle with `w.cast_hull(hull, path, filter)`. Body removal does
not affect a hull. Call `w.release_hull(hull)` when done. World closure frees
all remaining hulls. Rebuild them on restore. Foreign and expired handles
fail, including after a snapshot round trip.

Path starts at origin with a normalized rotation. Delta is world displacement
in meters. Spin is a world axis scaled by angle in radians about the moving
local origin, up to π per query. A pure rotation is valid. With zero spin,
supply more than 1e-8 m travel. Scene colliders stay at their current poses.
Parry 0.17.6 performs linear or nonlinear shape casts. Each Impact includes
a normalized time fraction, collider, outward world normal, world point on
the collider and moving witness on the hull. Check status before interpreting
geometry. InitialOverlap can have ambiguous witnesses, and OutOfIterations
or Failed reports an approximation. Unsupported pairs fail the query.

For an isolated target, `w.retry_hull(hull, path, filter, [0.8, 0.7])`
first runs the original query. Only a single Failed or OutOfIterations
result triggers another cast. Each caller-selected prefix scales both
spin and translation from the original start. Supply at most eight finite
fractions strictly between zero and one. Empty prefixes disable retries.
Invalid input or a failed original query returns None.

The returned HullTrial includes the number of attempts and the original
hits unless a prefix yields one Converged hit at a positive time against
the same collider. Its fraction is mapped back to the full interval.
A shorter miss cannot erase an unresolved result. Multiple hits and
initial overlaps pass through unchanged. A changed parameterization can
alter numerical convergence. A retry supplies candidate geometry, not a
proof of first contact or clearance. See the [rotating wall audit](../../examples/physics/character/ENDURANCE.md#rotating-wall-audit).

`w.ray_hits(rays, filter)` returns a flat vector with input index, collider,
distance in meters, world point and world normal. Each ray is solid and
reports the first hit per collider. An inside start can have distance zero
and no useful normal. Misses contribute no rows. A malformed ray fails the
entire batch. Two rays share a call, then five scalar reads copy each hit.
An empty batch returns an empty vector for a live world and valid filter.
Closed worlds and stale excluded bodies return None even with no rays.
Use ray_bodies when closest body alone suffices.

Both APIs sort by input index where applicable, then by fraction or distance,
body creation order and collider token. Filters apply group membership in both
directions, sensor inclusion and optional whole-body exclusion before hits
are returned. Stale exclusions fail nonempty queries. Apply custom predicates
or callbacks in Blood over the owned results after the query. No application
code runs inside the solver traversal. Early exit saves application work
only. Copied points survive removal, while removed collider handles go stale.

Use `w.collider(body)` to get a shape kind, world-space axis-aligned
bounds, membership bits and sensor flag. `w.debug_lines(mask, limit)`
extracts an owned wireframe from Rapier's debug renderer. Each line
carries its body and two world-space endpoints. The mask selects body
memberships independent of collision response. Set a limit of 1–262144
segments and check `truncated` before assuming complete geometry. The
limit bounds output storage, not the cost of tessellating a large shape.
For a packed upload, `debug_vertices(mask, mut output)` writes complete
XYZ XYZ segments into a caller-owned f32 slice. It returns a segment count
and truncation flag. Pass room for at least one segment. Only the first
6 × segments floats are written, up to the same 262144-segment cap. The
binding copies scalar fields from Rapier into the batch without sharing
pointers across WASM instances. Renderer order is backend-specific.
Use these segments for visualization, never for collision detection.

## Virtual capsule controller

`World.move_capsule(shape, center, desired, seconds)` runs Rapier's
KinematicCharacterController against the current scene. The application
owns position and velocity. Pass a desired displacement in meters and
add the returned displacement to the center. Gravity, input, acceleration,
turning and drag belong to the caller. The query creates no rigid body,
applies no impulses and advances no time. Start clear of obstacles. Sensors
are ignored. The mask selects obstacle memberships.

`World.trace_capsule` accepts the same arguments and returns the same
non-pushing movement plus owned samples in callback order. Each sample
records the obstacle collider, outward normal toward the capsule, world
witness on the obstacle, current rigid velocity there, cumulative travel
`applied` at the hit and optional cast status. Check for `.Some(.Converged)`
before relying on cast geometry. On the isolated flat support path the
status is None and the point is on the support at the tangent endpoint.
The trace can revisit a face or hit a curb that the capsule then climbs.
It does not enumerate all persistent contacts. Choose which samples still
constrain the mover. See [the corner study](character/README.md#simultaneous-contacts).

The capsule is aligned to the normalized up vector. Its height is twice
the sum of radius and half_segment. Both lengths must be in [0.001, 10000].
Use a nonzero up vector, a clearance offset at least 0.00001 m and below
the radius, and a duration of 0.000001 to 1 second. Configure slope angles
in radians with 0 ≤ climb_angle ≤ slide_angle ≤ π/2. A positive step_height
enables automatic stepping over non-dynamic obstacles with at least
step_width of space. A positive snap enables ground snapping. Both
default to off. Invalid inputs return None.

Movement includes grounding, slope sliding and an owned list of obstacle
handles and world-space normals in Rapier sweep order. A surface can be
hit more than once. A step can use some horizontal travel and briefly lift
the capsule above the surface. Include downward motion when appropriate
to settle onto it. See the curb test in [tests.blood](tests.blood) and the
landing fixture in [replay.blood](../../examples/physics/replay.blood).

**Sweep and initial penetration.** `w.sweep_capsule(shape, center, delta)`
returns ordered hard-shape hits along a translation at fixed orientation.
It uses the normalized up axis and mask, skips sensors and omits controller
offset, sliding, step and snap. For an already embedded capsule,
`w.recover_capsule(shape, center, limit, iterations)` returns a suggested
displacement without moving bodies. Apply it before requesting motion.
Each pass resolves the deepest penetration plus offset, breaking ties by
collider token. Contact depths are approximate. A clear capsule returns
zero. Unsupported geometry, invalid input, exhausted total correction
budget (0 < limit ≤ 1e6 m) or unresolved penetration after 1–32 passes
returns None. Recovery does not sweep the corrective path. Reject an
invalid spawn if trapped between obstacles.

**Support sampling.** From a clear pose call `w.ground(shape, center, reach)`.
The first hit along negative up wins, including a steep obstacle above a
walkable floor. A miss or invalid input returns None. `hit.point` is the
world-space obstacle witness and `velocity` samples that material point.
Normals and witness points are approximate, particularly for initial
overlap or mesh edges. A positive up component and an angle within
`climb_angle` mark a walkable surface. `correction` suggests downward
travel to leave normal clearance equal to offset, or zero for steep or
already close surfaces. The caller chooses reach and whether to apply
the correction. Skip snapping during deliberate upward movement.

For dynamic supports capture the body before stepping. After stepping,
`w.point_delta(body, previous, point)` gives the world displacement of
the old world point from the rigid pose change. Supply the old center
for rigid carry or the witness for contact motion. Feed displacement
through collision resolution. This measures a chord. Substep long turns
to approximate the arc and sample the support again. Rapier already
transfers kinematic platform motion in move_capsule. Avoid adding it twice.

`w.resize_capsule(shape, center, new_half_segment)` returns a candidate
center preserving the bottom along normalized up. Update both height
and center only on success. A solid overlap at the requested height
rejects the change. Sensors are ignored and the original mask is used.
Only the hard capsule must fit. Radius and up remain unchanged.

**Explicit obstacle response.** Call `push_capsule` in place of
`move_capsule` with a final mass argument in [1e-6, 1e6] kg to apply
Rapier's approximate collision impulses to nearby dynamic bodies. This
changes their velocities immediately. Their positions advance only on
`step`. Repeating the call can apply further impulses. Use `move_capsule`
for previews. A kinematic platform can contribute its tangential motion
to the returned displacement during ground contact. Use the same movement
duration and step duration to keep the two paths synchronized.

The [controller fixture](../../examples/physics/controller.blood) checks a
moving platform, a dynamic obstacle and a 30-degree ramp on both targets.
The native suite additionally checks that the same ramp can support a
capsule with a higher slope limit, pushing is opt-in and a 0.3 m curb can
be climbed with automatic stepping enabled.

## Scope and measurements

[Audit and pinned measurements](../../backends/physics-rapier/reuse.json)
record the Bloodshot API gaps and solver selection. Rapier provides both
targets from one source and passed this subset. No comparative Jolt or
Bloodshot timing was performed. Cargo.lock pins dependency checksums.
The native replay test compares position, linear velocity and quaternion
bits on every step of two independent 50-box piles at 60 Hz with a velocity
change every 100 steps. Timing covers one native step including sleeping
bodies, excluding reads and queries. This tests identical local builds only.

The shared Blood consumer runs two additional worlds on both targets,
checking a fixed joint, a sweep and an overlap before replaying forces and
impulses for 10,000 paired steps. It compares height and vertical velocity
bits and contact transitions within each target. Run
`CHROMIUM=/usr/bin/chromium python3 examples/physics/browser_test.py` after
the web build with Python Playwright installed. Omit CHROMIUM for
Playwright-managed Chromium. These checks do not compare binary trajectories
between platforms. Native package tests also cover sensor, teardown and CCD.

## Motion, inertia and packet operations

See [trajectory.blood](../../examples/physics/trajectory.blood) for a moving
wall, a fast projectile and filtered queries. Call `set_target(body, p, q)`
on a PositionKinematic before stepping. The last accepted target wins.
Each substep advances translation linearly and orientation by spherical
interpolation. Rapier derives velocity for contacts. A rejected step leaves
the target pending. Without a new target the body holds its pose. Teleporting
cancels the target. Portable BodyState carries the pose only for this mode,
since velocity is derived. Checkpoints and disk saves retain pending targets.

For dynamics, `set_ccd` toggles continuous collision detection. Read the
flag with `ccd_enabled`. The thin-wall test exercises a filtered obstacle
and a second solid obstacle. Extreme speed, rotation and repeated impacts
still warrant testing the chosen timestep and CCD subdivision cap.

`mass_properties` reports total mass in kg, local center in m, principal
moments in kg·m² and their local frame. On dynamic bodies, `set_extra_mass`
replaces the extra contribution while keeping all collider contributions.
Supply a local center and diagonal inertia about that center along body axes.
Mass and moments must each lie in [1e-6, 1e6], and each moment must be at
most the sum of the other two. Undo with `clear_extra_mass`. Use
`impulse_at` for a world-space impulse at a world-space point, or
`apply_torque_impulse` for angular impulse in N·m·s.

### Baking inertia

For separate colliders on a dynamic body, optionally call
`w.bake_inertia(body)` after assembling the body and before applying loads.
The default Rapier 0.22.0 path adds the outer product in the parallel-axis
shift. Two 1 kg unit cubes 2 m apart on X have a combined axial moment
of 1/3 kg·m². The default reports 13/3 kg·m². A unit X torque impulse
then yields 0.231 rad/s. Baking gives 3.000 rad/s.

Baking sums the current local tensors with each collider’s rotation,
center and effective mass (including any positive-mass sensors). It
subtracts the outer product as in the compound calculation above. It
wakes the body and stores the full result in the extra mass slot. All
collider densities become zero. Handles, materials other than mass,
filters and geometry stay intact. The operation leaves velocities alone,
so changing inertia in motion can change angular momentum and energy.

The call returns false without consuming mass settings for stale handles,
non-dynamics, disabled colliders, existing extra mass, missing positive
mass or unusable inertia. Rapier may diagonalize again when adding the
body tensor to transformed zero-density colliders. Before committing,
the adapter simulates this combination in body space and rejects any
nonfinite or greater than 0.005 absolute entry in
`I_requested × inverse(I_realized) − Identity`. This local numerical
check gives no guarantee for later edits, world rotations or integration.

- Shape changes and collider removal leave the baked contribution fixed.
  Adding positive mass later uses the upstream combination again.
- `set_extra_mass` replaces the baked tensor. `clear_extra_mass` removes
  it and can leave the body massless. Keep the source settings to rebuild or rebake.
- Exact checkpoints and same-build disk saves use existing Rapier fields.
  For [BPSC 5](GRAPH.md#version-5-authored-mass-recipes), retain source
  collider masses and set `GraphBody.bake_inertia` to true. Instantiation
  recomputes the tensor once from the authored shapes and materials.

The [Blood fixture](../../examples/physics/inertia.blood) compares both
paths for the cubes and a 45° rotated box offset on all three axes with
independent kilograms or density. The [oracle](../../examples/physics/inertia.py)
checks all three unit impulses using reduced mass and the analytic box
moments. It checks the upstream sign separately to flag dependency changes.
Each run saves after one step and compares orientation bits for 60 further
steps on its own host.

### Rebake after changing geometry

Keep authored kilograms and densities in application data keyed by part.
Use `mass_entry` to bind each setting to a particular collider generation,
body and current shape revision. The bound entries can be reused while
those identities remain current. Here the primary always weighs 1 kg.
The child derives its new mass from the replacement volume at 1 kg/m³.

```blood
let first = w.mass_entry(primary,.Kilograms { value:1.0 }).get()?
if !w.bake_inertia(body) { return false }
if !w.replace_shape(child,larger) { return false }
let second = w.mass_entry(child,.Density { value:1.0 }).get()?
w.rebake_inertia(body,[first,second],.KeepMomentum)
```

Choose the policy explicitly between simulation steps.

- `.KeepVelocity` retains world linear velocity at the center of mass and
  angular velocity. A moving center can change individual point velocities.
- `.KeepMomentum` retains linear momentum P and angular momentum about the
  unchanged body origin. In body axes, new spin is old spin plus
  `(oldCenter − newCenter) × P`. The adapter solves for angular velocity
  using the realized inverse tensor and transforms the result back to
  world axes. This uses f32 precision. Results outside ±1e6 per velocity
  component or nonfinite results fail. Neither policy preserves kinetic
  energy in general. Contacts, motors and loads can affect the next step.

Supply 1–4096 entries in current `collider_at` order, including density
zero for massless probes. Rebind a changed collider even when swapping
back to the same shape. Positive kilograms stay fixed and density follows
current volume. The dynamic body must have zero collider contributions
and positive extra mass. **Rebaking replaces the entire extra mass slot**,
including any manually installed ballast. The solver stores no provenance
marker. A new positive-mass collider blocks this workflow.

The adapter validates the full recipe and computes the new motion before
committing. A failed rebake leaves the body as it was at the call, including
any earlier geometry edits. Use a checkpoint before replacement if both
edits must roll back together. Exact saves carry the realized body state
in the existing format. Keep source settings separately and bind fresh
entries after restoring. Exact saves omit recipe bindings and scratch buffers.

[The live resizing fixture](../../examples/physics/rebake.blood) rotates
the assembly 90° and the child another 45°, then doubles child volume.
[The analytic test](../../examples/physics/inertia.py) checks the two
policies against box moments and orbital angular momentum. It also checks
stale bindings and same-host replay after a disk round trip.

### Change one collider's mass

Use `w.collider_mass(collider)` for an individual contribution in kg.
A massless probe returns `.Some(0.0)`. An expired handle returns `.None`.
For a dynamic body, change either the primary or a child in place.

```blood
let primary = w.collider_at(body,0).get()?
if !w.set_collider_mass(primary,.Kilograms { value:2.0 }) { return false }
if !w.set_collider_mass(payload,.Density { value:600.0 }) { return false }
let updated = w.mass_properties(body).get()?
```

Each call accepts [1e-6, 1e6] kg or kg/m³. Zero density remains available
when creating child probes. Invalid amounts, stale or foreign handles and
non-dynamic owners return false before mutation. Success wakes the owner
and recomputes mass, center and inertia from all colliders plus any extra
mass. A subsequent impulse uses the new properties immediately. Rapier
retains the collider handle, groups, active contact rules and geometry.
Geometry shared with another collider is unaffected.

The body origin, orientation, COM velocity and angular velocity stay
unchanged at the edit. The world COM can shift. Linear momentum, angular
momentum, kinetic energy and velocity at a particular world point can
therefore change. Apply any compensating impulses explicitly. Recompute
forces that depend on the lever arm. A previous torque stays accumulated.
Save the new mass configuration in your application when recreating
from descriptions. Solver checkpoints retain it.

[The ballast example](../../examples/physics/ballast.blood) uses two
1 m cubes 2 m apart. With 2 kg and 6 kg the local COM is at x = 1.5 m
and the moment about z is 22/3 kg·m². Before stepping, impulses of 8 N·s
and 22/3 N·m·s produce changes of 1 m/s and 1 rad/s. A sensor pair keeps
its original key through the edit and ends on body removal.

Run `examples/physics/verify.sh --web` followed by
`CHROMIUM=/usr/bin/chromium python3 examples/physics/browser_test.py`.
The [driver](../../examples/physics/ballast.py) compares 256 alternating
1 kg and 6 kg edits with removing and reattaching the shared child.
Both paths include world setup, handle checks, a 120 Hz step per edit
and cleanup. It reports medians over 12 measured runs per path after
two warmups. These timings include simulation and host overhead.
One x86-64 Linux run measured 0.72 ms in place versus 1.03 ms rebuilt
for 256 edits. Chromium measured 1.10 ms versus 1.75 ms on the same host.
Treat them as fixture observations. Recomputing mass scales with the
number and complexity of shapes attached to the edited body.

### Sustained forces and motion

Use `add_force_at(body, force, point)` with a world-space force in N
and a world-space point in meters. Rapier adds the force and evaluates
`(point - center_of_mass) × force` once, at the current pose. Attached
colliders and extra mass can shift this center away from the origin.
`add_torque` adds a world-space torque in N·m. These contributions
accumulate across calls and remain constant across steps. For a rotating
attachment, compute its world point and force every step and rebuild
the complete applied load from the application's sources.

`loads` returns the accumulated user force and torque. Gravity, contact
responses and impulses are excluded. `clear_forces` clears only force,
`clear_torques` only torque and `clear_loads` clears both. These calls
operate on dynamic bodies. Applying a nonzero load wakes a sleeping body.
Removing the load leaves current velocities unchanged.

`set_angular_velocity` takes world radians per second on dynamic or
velocity-kinematic bodies. Use `set_target` for position kinematics.
`set_dynamics` replaces both nonnegative damping coefficients (per second)
and gravity scale in one call, waking the dynamic body. Defaults are zero
damping and scale one. Scale zero disables gravity and a negative scale
reverses it. Read back with `dynamics`. Input components must be finite
with magnitude at most 1e6. Select physically reasonable values for the
body mass, inertia and timestep. Accumulated sums and resulting accelerations can exceed these input
bounds.

Exact checkpoints and same-build disk saves preserve these settings
and user loads. BodyState and BPSC omit them. Reapply them after
recreation when needed.

### Reading body vectors in bulk
Hosts with direct solver memory access can [gather positions or poses](GATHER.md)
in one call per frame with atomic publication.

Use one slot per requested body, including duplicates. Reuse arrays across
steps. For example, given two live bodies and a world in a function that
provides `physics.Solver` and returns a boolean, read both origins and
linear velocities before issuing commands.

```blood
let bodies = [a,b]
let positions = [physics.Vector {},physics.Vector {}]
let velocities = [physics.Vector {},physics.Vector {}]
if !world.positions_into(bodies,mut positions)
    || !world.velocities_into(bodies,mut velocities) { return false }
```

Both calls preserve request order and leave unused output slots untouched.
An undersized output fails before any write. Empty input validates the world.
Discard results on false since a stale or foreign handle or a nonfinite
component can fail after earlier pairs have been written. Positions are
world-space body origins in meters. Velocities are linear m/s at the center
of mass. Read both before mutating the world to sample one instant.

Each pair uses three 64-bit foreign returns carrying six exact f32 values.
An odd last body uses two returns. Four bodies thus need six calls in place
of twelve per field. This counts calls only. The
[save consumer](../../examples/physics/disk.blood) checks an odd batch
against scalar reads during replay.

### Command packets

`commands(operation, items)` sends four commands per foreign call. Choose
SetVelocity, Impulse, AddForce, TorqueImpulse or AddTorque for the entire slice.
AddTorque accumulates world-space N·m until explicitly cleared. Update exhaustive
Operation matches when upgrading. Results
are in input order. A rejected command returns false and processing continues,
including duplicate bodies. There is no rollback. `ray_bodies(rays, filter)`
sends two rays per call with a common filter and returns closest body handles
in input order. Misses and invalid rays both yield None. Use individual ray
queries for collider identity, distance or normal. Both packet APIs use
scalar arguments and copy results without exposing pointers.

### Reading constraint loads

`w.joint_impulses(joint)` reads the cached Rapier constraint rows.
The linear (N·s) and angular (N·m·s) triples use solver row order.
These are individual signed coefficients in the joint solver basis.
Do not interpret them as world-space vectors or as a net wrench.
`limit` and `motor` are separate signed scalar channels when enabled.
They use angular units on a hinge and linear units on a slider.
Fixed and spherical joints have neither channel. A removed joint,
a handle from another world or nonfinite output returns None.

`w.cached_normal_impulse(left, right)` reads the sum of normal impulse
magnitudes across manifold points for an active collider pair. It excludes
friction. Reversing the pair preserves the scalar. A valid pair without
active contact returns zero. Stale or foreign colliders return None.

Read immediately after stepping an awake mechanism. Both queries read
solver caches. Sleeping, editing, teleporting or restoring a world can
leave older values in place. Neither query collects intermediate steps
or supplies a timestamp. They have **different time bases** in the
pinned Rapier 0.22.0 solver.

- Joint rows contain the final internal solve. With no CCD subdivision
  or extra body iterations, its duration is seconds / outer steps /
  iterations. A capped motor's absolute row is bounded by its maximum
  force or torque times this duration.
- The normal cache includes the contact accumulator and warm-start
  history. Dividing it by the frame duration can give a misleading
  force. In a settled 2 kg, 10 m/s² calibration with a 10 ms outer
  step, the fixed joint's vertical row magnitude was 0.2 / iterations.
  The contact cache read 0.2 + 0.2 / iterations N·s at 1, 4 and 8
  iterations. Other contact histories can yield different
  values.

For implementation details see Rapier's `src/dynamics/solver/island_solver.rs`,
`joint_constraint/joint_velocity_constraint.rs` and
`contact_constraint/one_body_constraint.rs` under the solver directory,
plus `src/geometry/contact_pair.rs`. The [load fixture](../../examples/physics/ARTICULATED.md)
compares sustained loading, overshoot and an application-defined release.

### Driving groups of joints

`w.set_motors(joints, motor, mut accepted)` broadcasts one Off, Velocity or
Position setting to up to four joints per solver call. A short status
buffer fails before any change. Otherwise every slot is attempted in order,
including duplicates. A false result means at least one edit failed or the
world was invalid. Inspect the first `joints.len()` flags to identify
successful edits. They remain applied on partial failure. The tail is
untouched. Empty requests check only that the world is live. The
[mixed example](../../examples/physics/mixed.blood) updates 32 hinges with
eight calls. Motor targets persist between steps.

The [flywheel lab](../../examples/physics/flywheels.blood) runs from
`drop_demo.main` and the browser drop test. Two 2 kg spheres of radius
0.5 m have 0.2 kg·m² inertia each. Adding 1 kg with 0.8 kg·m² inertia at
the second wheel's center raises its total inertia to 1 kg·m². Applying
2 N·m for 0.1 s produces 1 and 0.2 rad/s. Both loads are cleared and
zero-speed motors with a 0.5 N·m torque cap brake for 0.1 s. The lab checks
0.75 and 0.15 rad/s within 0.0002 rad/s and compares hinge angles and
speeds bit for bit against a fresh checkpoint restore. Old joint handles
must fail on that copy.

## Saving and replaying a simulation

For mechanisms, terrain and solver settings see [BPSC 2–5 scene graphs](GRAPH.md).
For portable primitive authoring data see [the BPSC format](SCENE.md).
It is independent of the backend-specific checkpoints described below.

**Portable recreation.** Keep the original Description and your own stable
identifier for each body. `world.capture(body)` returns BodyState with
position, quaternion, linear velocity and angular velocity. Supply that state
and description to `target.recreate(desc, state)` for a fresh handle, or
use `target.set_state(body, state)` to teleport an existing body. State
components follow the 1e6 bound, rotations must be nonzero and are normalized,
and fixed bodies require zero velocity. Recreating starts with fresh contacts,
forces, joints and sleep state. Setting state wakes a dynamic body while
retaining existing forces and constraints. Scene queries see the new pose
immediately. Pair state reflects the last solver step.

**Rapier checkpoint.** `world.checkpoint()` saves an independent, thread-local
copy of the pinned solver state including gravity, bodies, broad and narrow
phase, joints, sleep state, forces, CCD and pending collider removals.
`save.restore()` makes a new world every time, even after the original closes.
Use `copy.restored_body(source_body)` and `copy.restored_joint(source_joint)`
to obtain fresh handles. Old handles fail directly in the new world.
Release the checkpoint with `save.release()` and close each world separately.
The checkpoint does not retain previous event output, query scratch or
application data. Rebuild the application's body mapping and keep the input
stream, step duration and substep schedule alongside any replay.

The adapter checks version 0x00160001 (Rapier 0.22.0 with enhanced
determinism, schema 1). Record `physics.BACKEND` and
`physics.CHECKPOINT_VERSION` with the application replay. The checkpoint
is an in-memory handle scoped to this solver instance. Use the separate byte API below for disk saves. Linux and Chromium each test
restoring twice, rejecting foreign handles and comparing 240 subsequent
steps against an active contact simulation by vertical position and
velocity bits and pair state.


## Durable local saves

Call `world.save_bytes()` and write the returned bytes with your host's
binary file API. `physics.World.load_bytes(data)` returns a fresh world or
None. The SDK never opens files. Store application data and the mapping
between your stable keys and zero-based live creation order alongside it.
Use `body_at` and `joint_at` immediately after loading to reconstruct the
mapping. Removing objects changes those ordinals. In-memory checkpoint
rebind handles are deliberately unavailable after loading bytes.

Use **trusted local files only**. The 16 MiB envelope carries a BSPORT
signature, rapier3d/0.22.0+enhanced-determinism, disk version 0x00160002
(0x00160003 with contact rules, 0x00160004 with pending contact refresh,
0x00160005 with explicit compound inertia),
architecture, total length, bounded fixed-width little-endian bincode data
and CRC32. CRC detects accidental corruption. It provides no authentication.
Rapier deserialization assumes valid internal structures. Do not accept
arbitrary downloads or network payloads. Keep the same locked build and
architecture. Disk schema 2 includes solver settings. Schema 3 additionally
stores and validates contact rules. Schema 4 also records the generation
and slot of solid colliders awaiting a contact refresh after replacement.
Schema 5 prefixes the schema 4 data with a pending-refresh flag and
original density or fixed-kilogram policies keyed by collider slot and
generation. Rapier stores the explicit tensor in place of the original
mass setting, so this metadata is needed for subsequent edits. When
entering a compound from a regular collider, the adapter distinguishes
the two policies by comparing two known volumes on a detached clone.
Earlier readers reject unknown schemas. Legacy saves keep the tensors
that were recorded until the application explicitly updates the shape
or its mass. Original schema 1
files load with the original defaults. Scratch and prior event outputs
are excluded as with in-memory checkpoints.

### Inspecting compatibility

`physics.inspect_save(data)` checks the envelope and CRC without constructing
a world. `SaveInfo.version` is the disk schema, independent of the in-memory
checkpoint API. Compare `target` against `reader_target` (1 wasm32, 2 x86-64,
3 aarch64, 0 unknown). Only interpret metadata after checking the status.
`stores_settings`, `stores_rules` and `pending_refresh` describe recognized
schemas for Ok or Target. Schema 4 includes the rules section even when empty.

Use `physics.World.load_checked(data)` for a single validation and load.
Its `SaveLoad.world` is Some only on Ok. Close that world when finished.
`load_bytes` retains its existing Option interface. Rebuild the Blood client
and native or WASM adapter together when adopting these APIs.

| SaveStatus | Meaning |
| --- | --- |
| Ok | Inspection accepted the envelope, or a checked load created a world |
| Size / Length | Outside the buffer limits or inconsistent declared length |
| Signature / Backend | Missing BSPORT prefix or different backend tag |
| Checksum | CRC mismatch |
| Schema / Target | Unknown disk version or incompatible architecture |
| Payload | Invalid solver data, settings, references or failed handle rebinding |
| Exhausted | No world ID available after rebinding |

A successful inspection alone cannot establish payload validity or identify
the exact application build. Keep your build ID alongside the save if required.
The reader rejects incompatible records without conversion. A portable
SceneGraph must come from separately retained descriptions. Restore creates
new body and joint handles. Shape resources and clearance revisions belong to
the original world. Reacquire colliders, store fresh resources and plan again
after a load. Never persist runtime handles as application IDs.

See [the recovery fixture](../../examples/physics/recovery/) for a measured
comparison of previous and current readers, pending edits and cold scene
reconstruction.

The verification script needs Python 3 and, for web builds, Node. It writes
a contacting world in one process and loads it in another for each target.
It compares all 240 subsequent samples of height bits, vertical velocity
bits, event count, rotor X speed and angular Z speed with uninterrupted
execution. The rotor starts with both loads active and clears force after
60 frames and torque after 120. It also checks damaged,
truncated and extended files. Chromium independently tests a second pair
of WASM instances. See [the host fixture](../../examples/physics/disk.blood).


## Query and event benchmark

Run `examples/physics/verify.sh` to run the release Rust tests serially.
On a Linux x86-64 Intel Xeon Platinum 8573C with Rust 1.90.0, query4096
measured 512 filtered two-hit sphere sweeps over a 64×64 grid. Warm p50/p95
were 388/480 ns indexed and 65,770/89,972 ns with a full scan. The first
indexed query including tree construction took 354,834 ns. These times
include reading hit fields in Rust. A separate scan comparison checked
all hit fields for 288 queries before and after motion and removal.

The same run measured 5.98 ms for a cold step starting 1,024 floor contacts,
and 26.87 ms for 30 substeps recording 1,024 sensor enters and 1,024 exits.
These whole-step figures include collision detection and solving.
Measurements vary with workload and machine.

## Dynamic packet benchmark

Run `cargo test --release --locked --manifest-path backends/physics-rapier/Cargo.toml packet_scene -- --nocapture`.
Each frame alternates the sign of a 0.01 N·s horizontal impulse per ball,
steps 1/60 s against a shared floor, then checks a filtered downward ray
per ball. The adapter timing covers the Rust packet entry points, simulation
and hit checks. Blood FFI, browser and graphics costs are outside the timer.
After 10 warmup frames, 60 samples on Linux x86-64, Xeon Platinum 8573C,
rustc 1.90.0 release and Rapier 0.22.0 gave these per-frame times.

| Dynamic bodies | Median (ms) | p95 (ms) |
| ---: | ---: | ---: |
| 50 | 0.072 | 0.095 |
| 500 | 0.740 | 0.860 |
| 4,096 | 7.545 | 13.977 |

## Native Blood application benchmark

`examples/physics/verify.sh` builds [the timed entry point](../../examples/physics/bench.blood.in)
in the isolated consumer and summarizes 60 measured frames after 10 warmups.
It uses the same layout and workload as packet_scene. Each frame allocates
and extracts commands and rays from the application's body list, sends the
commands, steps, requests closest bodies and checks all results. Setup,
printing, rendering and teardown are outside the timer. A second timer
measures one checked Blood `ccd_enabled` call per body, including the foreign
call, handle lookup, option conversion, loop and assertion. This measures
the real API path. It cannot isolate the ABI transition alone.

| Bodies | Frame median / p95 (ms) | Checked CCD median / p95 (ns per call) |
| ---: | ---: | ---: |
| 50 | 0.072 / 0.144 | 16.0 / 19.4 |
| 500 | 0.792 / 0.969 | 33.2 / 41.2 |
| 4,096 | 8.145 / 9.385 | 52.1 / 78.0 |

These are Linux x86-64 observations on the same CPU as the adapter run.
Timing variation between runs precludes inferring isolated overhead by
subtracting the two tables.

## Independent browser profile and cross-target checks

Build with `examples/physics/verify.sh --web`, then run
`CHROMIUM=/usr/bin/chromium python3 examples/physics/profile_browser.py`
with Playwright. The local server enables cross-origin isolation for
performance.now(). Each size gets fresh solver and consumer instances.
The same [Blood workload](../../examples/physics/workload.blood) drives
both native and WASM profiles. Timers include application command and ray
extraction, stepping, filtered queries and checked results. Setup, the
separate CCD reads and rendering are outside the frame timer. The browser
time includes the host timing marker boundary. The harness permits only
the three listed sizes and the mixed and controller fixtures below, with 10 warmup frames and 60 measured frames each.

| Bodies | Native median / p95 (ms) | Headless Chromium 156.0.8078.79 median / p95 (ms) |
| ---: | ---: | ---: |
| 50 | 0.072 / 0.181 | 0.270 / 3.680 |
| 500 | 0.780 / 1.329 | 1.300 / 1.965 |
| 4,096 | 8.000 / 8.924 | 12.135 / 14.375 |

The separate [mixed fixture](../../examples/physics/mixed.blood) originally measured
**0.493 / 0.556 ms** native and **0.675 / 0.900 ms** Chromium (median /
p95, same sampling and host). Its 97 bodies include a floor, 32 capsule
arms, 32 spherical loads and 32 boxes. Each timed frame updates 32 limited
hinge motors, steps all 64 joints and 32 conveyor pairs twice at 1/120 s,
extracts collider poses, and checks angles, contacts and identities.
The last frame checks travel. These historical timings predate motor batching. There are no ray queries in this workload.

[128 virtual controllers](../../examples/physics/actors.blood) took
**0.462 / 0.547 ms** native and **0.745 / 1.640 ms** Chromium (median /
p95). Each frame steps the world and advances each center horizontally
by 3 cm, samples support and checks travel. Eight static strips share
one stored box. There is no actor-to-actor collision, rendering or path
planning.

**Supported slide regression.** The separate slide_trace replay adds
4 cm downward displacement to every 3 cm forward request on the same
24 × 0.4 × 2 m boxes. The original native trace drifted horizontally by
0.097971 m in 70 ticks. The corrected implementation projects the request
onto a level face only for a single solid box spanning the entire footprint
and a nonpenetrating start within controller offset. The up axis must
match a box axis to within 1e-6 per transverse component. Contact reports
the supporting body and up normal. Push, kinematic platforms, competing
colliders, slopes and edge crossings retain Rapier's full controller.
These other configurations do not inherit this error bound.

The lab replay checks all 8,960 XYZ positions against analytic travel
within 0.00005 m per coordinate, and compares native and Chromium traces
within 0.00001 m. Run verify.sh --web followed by browser_test.py to
repeat both checks. Separate tests cover yaw, downhill travel and walls.

[Stress checks](../../examples/physics/stress.blood) run through the same
external Blood consumer on native and WASM. They launch 32 CCD spheres
at 300–1,075 m/s against a 1 cm wall from both directions in a 20 ms step,
replay a moving surface from a local save, and check 480 consecutive
resting frames after 120 settling frames. These checks cover this geometry
and time step only.

This paired run used Linux x86-64. Short browser samples can include JIT
compilation and scheduling outliers. Treat these as observations for the
fixture, without assuming a frame rate or a performance threshold.

The web verification script also runs [compare.py](../../examples/physics/compare.py).
Independent Linux and Node WASM simulations matched all 240 samples of ball height,
vertical speed, event count, rotor X speed and rotor Z angular speed bit for bit. The script reports
differences for future builds. Each target rejected the other's disk save.
Matching these fields in this scene gives no guarantee of general cross-build
determinism or portable solver state. Browser replay checks remain independent.

Release tests exercise 2,048 world and checkpoint lifecycles, including
stale handles and duplicate releases, and require both registries to end
empty. The 16 MiB limit applies to byte saves. Live checkpoints are
application-managed copies with no such limit. Tests also exercise oversized
and truncated inputs and a one-bit change at every byte of a small save.
