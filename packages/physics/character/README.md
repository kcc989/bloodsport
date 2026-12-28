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

The browser eases leg targets into a stationary stance between 0.67 and
0.31 m from the front face of the demonstration wall. It solves both leg
chains again and leaves simulation state unchanged. This visual correction
uses known wall coordinates. It does not pin feet to arbitrary terrain or
perform limb collision detection. The clip continues on its own clock.
The overhead view shows the physical capsule and deck for comparison.

### Replay and profile

The independent hosts compare 60 pose records to 1e-5 per component and
617 ticks to 1e-4 across acceleration, braking, strafe, rotating support,
20° and 55° slopes, a ledge and the wall. The first two cycles request
2.8000 m of root X and achieve 2.1401 m before the bypass. The native
test checks the shortened knee and toe extents at eleven blend weights.

The separate 128-controller run uses one host call per tick, one shared
floor, staggered clip phases on half the actors, steering on all actors,
and braking after tick 35. It checks final positions and velocities across
hosts. Actors do not collide with one another. Timers include the solver
step, steering, collision and probe queries, and state writeback. Clip
preparation and rendering are excluded. After ten warm-up frames, 60
samples on Linux x86-64 (Xeon Platinum 8573C) measured median / p95
0.304 / 0.405 ms native and 0.900 / 1.400 ms in Chromium 156. Timing
includes host overhead and depends on browser clock resolution.
