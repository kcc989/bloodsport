# Headless 3D physics

Run `examples/physics/verify.sh --web` from the repository root. The script
builds the locked Rapier archive, runs the native replay benchmark, stages a
two-package Blood workspace, checks and tests it, runs the Linux consumer
and builds the same drop test for the browser. Omit `--web` for native only.

Tested with Blood 0.0.25, Clang and LLD 19.1.7 on x86-64 Linux, Rust 1.90.0
with the wasm32-unknown-unknown target, and Chromium 156.0.8078.79.
For the browser, serve the generated files locally with
`python3 -m http.server 7314 --bind 127.0.0.1 --directory backends/physics-rapier/target/web`.
Open http://127.0.0.1:7314/ and expect PASS and a center height near 0.499 m.
Both builds must find the ball by ray and confirm its floor contact. Each
WASM module owns its memory. Only scalar values cross between instances.
The web example manifest enables linker imports only for the WASM build.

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
A body owns one ball or box collider with Rapier default material and density.
Use radii and half extents in [0.001, 10000]. Coordinates, gravity, velocities
and ray inputs must have magnitude at most 1e6 per component. Use 1–256
substeps, each lasting 1e-6 to 1 second. Kinematics are velocity driven.
Read rotation as quaternion xyzw. Both bodies must accept the other's
membership through their masks. Pair reports the final narrow-phase state
from stepping, so transient substep contacts may be missed. Sensors report
overlap without response. Rays normalize direction, include sensors, apply
the supplied membership filter and return the closest solid hit, including
distance zero from inside. A miss or invalid ray returns None. The first ray
after mutation or stepping rebuilds the query index.

## Scope and measurements

[Audit and pinned measurements](../../backends/physics-rapier/reuse.json)
record the Bloodshot API gaps and solver selection. Rapier provides both
targets from one source and passed this subset. No comparative Jolt or
Bloodshot timing was performed. Cargo.lock pins dependency checksums.
The native replay test compares position, linear velocity and quaternion
bits on every step of two independent 50-box piles at 60 Hz with a velocity
change every 100 steps. Timing covers one native step including sleeping
bodies, excluding reads and queries. This tests identical local builds only.

Still missing are forces, custom materials and mass, joints, event streams,
complex geometry, ray normals, shape sweeps, batched queries and snapshots.
The two-target proof covers the drop fixture. The broader conformance and
replay tests currently run on Linux.
