# Swapping physics and navigation tiles together

From the repository root run `examples/physics/regions/run.sh --web`. Omit
`--web` for Linux only. Put Blood 0.0.25 and LLVM 19 on PATH. Use the physics
Rust toolchain, C++17 and Git. The web run additionally needs the Rust
wasm32-unknown-unknown target, npm, Python Playwright and Chromium. Set
`CHROMIUM` to a local browser executable if needed. The navigation build can
use an existing clean Recast v1.6.0 checkout through absolute `RECAST_SOURCE`.

The script packs the committed SDK, installs and audits physics, bloodsport.nav
and nav_web in a temporary workspace, then builds both adapters there. The
Blood templates keep the two alternative navigation implementations out of
the repository's physics demo package. The host selection substitutes only
the service list in the shared application. Linux creates the BSN1 recipe
used by both runs. Chromium serves the locked dependencies locally.

## Ownership and failure boundaries

A 12 by 4 metre strip has three cells. Cell 0 remains occupied. The second
slot alternates between cell 1 (connected) and cell 2 (isolated). A dynamic
ball falls onto cell 0. Both fixed bodies receive fresh handles on every
successful publication, including the one under the ball.

1. Keep one Window per world. Its revision identifies the two cell, body and
   primary collider bindings plus a navigation mesh. Reject stale requests
   before allocating anything.
2. Bake a candidate mesh independently with restore_tiles or an empty
   recipeCache. Check connectivity and a local path on the destination tile.
   This costs a second mesh and a fresh bake. Updating the current mesh
   directly would retire it before the physics batch could be checked.
3. Publish both placements between steps under exclusive application
   ownership. On rejection release the candidate and retain the previous
   window. On success bind primary colliders in placement order, swap the
   window and close the retired mesh. Invalidate cached paths at this point.
   A missing primary collider after publication is a fatal invariant failure.
   There is no rollback after the solver accepts the batch.
4. Only then resume simulation. This ordering assumes a single writer and no
   intervening callbacks or queries by other readers. Concurrent applications
   must serialize the whole operation. Navigation still applies its voxel and
   agent clearance rules at tile edges. Collision uses the full box footprints.

Each of 64 cycles tries a stale revision, a one-cell budget for two cells and
a released shape. After each rejection the original ray hits, vacant cell,
local route and cross-tile reachability are checked. After each successful
swap both old bodies and colliders must fail lookup and the old mesh must
return the closed status. Chromium also tracks every adopted mesh through
release. Both hosts compare all 64 post-step heights exactly for this fixture.

The first timer includes initial world creation, all rejected and successful
edits, queries, teardown of the mesh and 64 simulation ticks. The second
timer covers 240 uninterrupted 60 Hz steps in the resulting three-body world.
It includes a single host call and permits sleeping. These figures describe
a small integration check, with no prediction for large streaming worlds.

One Linux x86-64 source-kit run measured 21.081 ms for the full cycle and
0.428 ms for the subsequent steps. Chromium measured 200.5 ms and 1.3 ms
respectively. Both ended the trace at 0.24871734 m for a 0.25 m radius ball.
Timing varies with host load and browser warmup.
