# Portable primitive scenes, version 1
For joints, terrain and compound shapes see [BPSC 2–4 scene graphs](GRAPH.md).


Use `Scene.encode()` and `Scene.decode(data)` for application-authored
initial conditions. Both are pure Blood functions. `scene.instantiate()`
needs the solver and returns a fresh world with zero velocities and one
primary collider per record. It closes a partially built world on failure.
Map each application key to `world.body_at(i)` immediately after creation.
The example [table.blood](../../examples/physics/table.blood) creates,
serializes, loads and simulates a platform and ball.

The format contains no Rapier data. There is no simulation history, joint,
extra collider, CCD setting, pending target or application metadata.
A primitive record cannot describe a triangle mesh, compound or custom
predicate. Use an application format for those. For exact continuation
on a compatible build use the separately documented solver checkpoint.

## Wire format

All numbers are 32-bit little-endian unsigned integers or IEEE 754 binary32.
A vector is three floats in XYZ order. Positions and dimensions use meters,
time uses seconds. All floats must be finite. The byte length must be
exactly 24 + 76 × count. There is no padding, checksum or compression.

| Header byte offset | Field |
|---:|---|
| 0 | Four ASCII bytes BPSC |
| 4 | Version 1 |
| 8 | Body count, 0–4096 |
| 12 | Gravity vector, each component within ±1,000,000 |

| Record byte offset | Field |
|---:|---|
| 0 | Nonzero application key, strictly increasing |
| 4 | Motion, 0 fixed, 1 dynamic, 2 velocity kinematic, 3 position kinematic |
| 8 | Primitive, 0 ball, 1 box, 2 vertical capsule |
| 12 | Sensor, 0 or 1 |
| 16, 20 | Collision membership and mask |
| 24 | Dimensions vector |
| 36 | World position vector, each component within ±1,000,000 |
| 48 | Rotation quaternion XYZW, squared length within 0.0001 of 1 |
| 64 | Friction, 0–100 |
| 68 | Restitution, 0–1 |
| 72 | Density in kg/m³, 0.000001–1,000,000 |

A ball uses (radius, 0, 0), a box uses three half extents, and a capsule
uses (radius, half segment length, 0). Each used dimension must be between
0.001 and 10,000 inclusive. Decode validates structure and numeric bounds.
A valid mutation can change the scene. Verify integrity separately if needed
and enforce resource budgets before simulating large piles of overlapping bodies.

## Compatibility check

Run `examples/physics/verify.sh --web`, then the Playwright browser test
described in the package README. The native executable library emits a
176-byte example and verdicts for every one-bit mutation. Chromium checks
the same bytes and verdicts, rejects every shorter prefix and exercises
the simulation in independent worker instances. This checks two targets
using the Blood implementation. Independent third-party readers remain
untested.
