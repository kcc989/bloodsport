# Physics coverage and remaining gaps

This maps the [portable physics requirements](../../docs/SPEC.md#portable-physics-api)
to Rapier 0.22.0 with enhanced determinism on x86-64 Linux and browser WASM.
The [backend audit](../../backends/physics-rapier/reuse.json) records the
source selection. No second backend has been tested for API or solver parity.

Run `examples/physics/verify.sh --web` and then
`python3 examples/physics/browser_test.py` from the repository root.
The first command builds an isolated two-package Blood consumer and tests
the native backend and WASM. The second uses Playwright and Chromium.
Fixture filenames below refer to [examples/physics](../../examples/physics).
[Package tests](tests.blood) cover additional invalid inputs and lifetimes.

| Area | Implemented and exercised | Boundary or remaining gap |
| --- | --- | --- |
| World and clock | Gravity, solver settings, explicit substeps, activation and CCD in `rig.blood` and `trajectory.blood` | A world belongs to one solver instance and thread. Applications choose the schedule and close the world. CCD has a bounded subdivision budget. |
| Bodies and motion | Fixed, velocity and position kinematics, dynamics, impulses, mass properties, axis locks, damping, gravity scale, persistent forces and torque in `trajectory.blood`, `disk.blood` and package tests | A point force accumulates a world torque once. Applications must recompute moving lever arms. Body origin can differ from center of mass. |
| Geometry and materials | Primitives, convex hull, indexed mesh, heightfield, stored convex compounds with linear casts in `compound.blood`, and multiple colliders with local transforms and live mass and shape replacement in `reshape.blood`, `ballast.blood`, `geometry.blood` and package tests | Use separate colliders for independent groups, sensors or materials. Shared geometry handles are world-local. |
| Constraints | Fixed, spherical, hinge, slider, radial spring and rope joints, runtime inspection and removal in `rig.blood` and `sandbox.blood` | Single-axis limits and motors apply to hinges and sliders. No general six-axis joint configuration. |
| Contacts | Collision and solver masks, sensors, transitions, bounded active graphs, contact timelines and pair policies in `timeline.blood`, `network.blood`, `contacts.blood`, `query_replay.blood` and package tests | Final pair state misses transient contacts. Consume the event stream before stepping again. In-solver policy choices are bounded. |
| Queries | Rays, shape sweeps, overlaps, prepared casts, filtered batches and ordered moving hits in `prepared.blood` and `query_replay.blood` | Moving targets translate at fixed orientation. Custom geometry uses AABB candidates and a caller predicate. Solver response for arbitrary user geometry is unavailable. |
| Streaming | Checked batch insertion, replacement and removal, shared geometry reuse, immediate queries and delayed sensor exits in `stream.blood` | Up to 4096 bodies per call. Applications select regions and own scheduling. |
| Bulk access | Command packets, rays, caller-owned position and velocity buffers in `workload.blood` and `disk.blood` | [Host gather](GATHER.md) publishes atomically. A failed Blood vector read can leave a prefix written. No concurrent mutation or implicit step. |
| Exact continuation | In-memory checkpoints and fresh-process saves in `replay.blood`, `disk.blood` and `compare.py` | Trusted saves only, with compatible backend, schema and target. Matching sampled fields across targets does not imply portable solver state. |
| Portable authoring | [BPSC 1](SCENE.md) primitives and [BPSC 2–5](GRAPH.md) graphs in `scene_test.py`, `graph_test.py`, `radial.py` and `recipe.py` | Recreates authored initial conditions. No contact cache, accumulated loads or runtime handle identity. |
| Optional controller | Capsule movement, ground and support queries in `controller.blood` and `lab.blood`. [Character](character/README.md) adds per-axis acceleration, braking, drag, turning and support-relative feedback with a separate verification script. | The caller selects movement axes, desired facing and support carry. No animation or input dependency in the solver. |
