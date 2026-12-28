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
