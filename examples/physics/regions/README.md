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
2. Bake a candidate mesh independently with Detour.window or an empty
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

## Independently delivered floors

The same command also builds five separate BSC1 files in the temporary
workspace. Native reads and Chromium fetches each file independently in
the order 2, 1, 0, 4, 3. The hosts retain the manifest order by file index.
Files 0–2 describe the three cells at asset revision 7. The last two
deliveries supply revision 6 of the first cell and a valid revision 7
alternative raised 25 cm. The CRC list comes from the authoring pass.
These local reads exercise a controlled delivery order. There is no network
race or production asset authentication in this test.

For each window the Blood application selects only two files. See
`assemble` in [main.blood.in](main.blood.in) for the boundary between
the test deliveries and the application. It passes the active request,
delivery generation, expected asset revision and sorted specifications to
[assemble_chunks](../../../packages/nav/README.md#independently-delivered-geometry).
The resulting BSN2 must describe two complete, level 4 m squares with
the fixture's exact winding and shared coordinates. A checksum-valid slope
or translated floor would disagree with the installed physics boxes.
The application rejects such a mismatch before updating the candidate
buffer. A fresh mesh then checks the local destination, connection and
vacant cell before the solver accepts the batch. The active cell selection
changes horizontally, so each candidate uses a new mesh. Height-only edits
with fixed topology have a separate navigation update API.

Each cycle injects five failures before the three original publication
tests. Cancellation sets the active generation to zero. A late reply
uses the previous generation. An old file carries its own correct checksum
but an obsolete asset revision. A damaged file fails its checksum. The
raised alternative passes assembly and fails the physics footprint check.
Each failure must preserve the previous recipe bytes, route checks and
ray bindings. One extra short-buffer rejection occurs before world creation.

The two 64-step traces per host must agree exactly, including the dynamic
body settling while both tiles are replaced. The chunk timer starts after
delivery and includes assembly, 512 rejection checks, publication and
simulation. The original exclusive-writer and post-acceptance failure
contract applies to both paths. An asynchronous producer must recheck its
generation under the publication lock after any suspension.

## Overlapping local deliveries

Each asynchronous run keeps one world alive while two requests are in flight.
[delivery.py](delivery.py) drives the same schedule on Linux and Chromium.
Native file reads run on two worker threads. Each reads the first file and
waits on an event before reading the second. In Chromium both requests use
real fetch promises. Playwright holds the second response for each request
until the driver fulfills it. The driver checks that the workers or fetches
are actually pending before advancing simulation. No external server runs.
These gates make completion order repeatable. They do not measure network
latency or exercise simultaneous solver access.

[Live](live.blood.in) is application state. Allocate a fresh zeroed buffer of
`region_size()` bytes, aligned to eight bytes or better, and pass it as one
record. Never copy it or edit its fields. Only the simulation thread calls
these exports. The browser and native builds use their own ABI layouts.
The native adapter uses the public Detour service directly to retain a scalar
mesh key. The example checks creation-order body keys before looking up the
primary colliders. Its four-body ordering assumes no external body edits.

1. Open the world with the complete recipe. Choose the floor policy before
   the first request. Request before dispatching I/O.
   A nonzero ticket supersedes older work. Zero means no new request. At most
   two tickets can be outstanding. Cancel revokes authority immediately but
   the request still occupies a slot until completion. Never recycle tickets.
2. While waiting, tick with the expected live revision. The fixture checks
   ray hits, missing tiles and routes on both sides of each step. It validates
   the falling ball's identity, lateral position and vertical trajectory.
3. On completion, call acquire once for that ticket outside any publication.
   A stale or canceled completion drains its slot and returns zero. The current
   completion grants an exclusive token. Until finish, requests, cancellation,
   ticks, shutdown and other acquisitions are refused. This is a single-writer
   protocol. The token cannot synchronize concurrent threads.
4. Finish immediately with the token, three trusted checksums and the two
   selected files, or empty data for failed I/O. A wrong token returns zero
   and leaves ownership unchanged. The matching call consumes the token.
   A result of 1 means published, −1 means rejected with the old window live,
   and −2 means stop the session due to an invariant failure. No rollback is
   available after solver acceptance. Drain all workers before shutdown.

In each default run eight pairs complete newer-first. Each pair spans four ticks with both
requests outstanding and four more with the older one pending. Four newer
requests publish, two are canceled and two are short. All eight older replies
are stale. The test compares all 64 post-step heights across hosts, checks
the expected revision on every tick, and rejects reused publication tokens.

### Sustained contact and lifetime comparison

Run `examples/physics/regions/run.sh --web --stress` to repeat the schedule
32 times per policy. Each policy sees 2,048 ticks and 512 requests. Of these,
128 publish, 64 are canceled, 64 deliver truncated bytes and 256 arrive late.
The driver also retries old tickets after subsequent requests occupy both
slots. The first ball settles. A second ball receives 3 m/s upward velocity
every 64 ticks and must rise and land each time.

The default policy replaces both bodies. Calling `region_policy` with 1
retains the body under both probes and replaces only the other tile. This
fixture can do that because cell zero always has exactly the same collision
geometry, transform, groups and material. Any application allowing changes
to these inputs must compare them before choosing reuse. Both modes still
assemble the complete candidate and stage a fresh navigation mesh.

`region_sample` checks the active contact graph against the two probes and
the current floor. The driver compares graph membership with begin/end
transitions per probe. A begin and an end may occur in one tick. Removal
events must identify the retired floor. Handles are compared within each
session. Only the normalized trace crosses hosts, including step number,
revision, both heights, active pairs, begins, ends and removals. Each mode
must match exactly between native and Chromium. Different contact histories
can produce different heights between modes.

Every sampled world must have four bodies, one collider each, and zero
caller-held shape resources. Installed colliders still hold their geometry.
During publication a second navigation mesh can coexist with the old one.
The browser tracks adopted meshes explicitly and requires one at each sample
and zero at teardown. Both hosts verify retirement by querying old mesh keys,
including after shutdown. The driver retains a bounded trace and key sets for
the duration of this test. These are logical resource checks. They do not
measure allocator capacity or prove absence of native heap leaks.

An isolated run matched all 4,096 asynchronous ticks per host across the
two policies. Both runs used 129 successive mesh keys each. Full replacement
used 258 distinct floor body keys and produced 127 removal events for the
resting probe. Reuse used 130 floor keys and produced zero such removals.
The first swap preceded landing, explaining the 127 removals in 128 swaps.

### Distinguishing retained capacity from live resources

Use `examples/physics/regions/run.sh --web --memory` on Linux with GCC,
LeakSanitizer, glibc 2.33+ and readable `/proc/self/smaps_rollup`. Omit
`--web` for the native checks alone. Run normally with assertions enabled.
The memory pass uses eight fresh pairs of sessions in one process per host,
each with 512 ticks per policy. Every trace must match the first pair. The
driver discards subsequent trace buffers before sampling. Adding `--stress`
raises each session to 2,048 ticks.

The standard memory run covers 8,192 asynchronous ticks, 2,048 deliveries,
512 accepted replacements, 512 canceled or truncated replies and 1,024
late replies per host. All handle, ownership and contact checks from the
stress run remain active. The host samples memory after both worlds close
and the worker queues drain. Figures are bytes.

* On Linux, RSS includes the Python driver, threads, trace storage and
  mapped code. The host collects Python cycles first. The glibc mallinfo2
  fields report arena bytes in use, free arena space and mapped allocations.
  Thread caches can appear in use. The final trim attempts to release free
  pages. Only the memory test requests this trim.
* In Chromium the driver reads linear memory byte lengths for Blood,
  Rapier and Recast after freeing the delivery buffers. These values record
  capacity. A stable value can hide growth inside reserved memory. JS heap
  and browser-process RSS are outside this measurement.

[memory.c](memory.c) runs the same native chunk entry point directly in
three separate child processes. Each repeats the synchronous 64-replacement
fixture 128 times, compares the traces byte for byte, advances 240 more
steps per session and verifies that closed world keys fail. One child uses
the inherited allocator settings. Another disables the glibc thread cache
for that child alone. The third uses GCC LeakSanitizer on the host to detect
unreachable intercepted allocations at exit. This check does not cover every
allocation inside custom pools or prove that all reachable objects are needed.

The native caller pairs `blood_thread_enter` with `blood_thread_leave` on
the calling thread after all worlds close. During diagnosis, omitting leave
produced two 264-byte allocations in Blood runtime block creation at exit
after 1, 8, 32 and 128 sessions. Adding leave cleared the report without
changing the solver. Worker threads never call Blood.

In an x86-64 Linux source-kit run, native driver RSS rose from 15,880,192
bytes after pair four to 15,892,480 after pair eight. In the separate C
control, RSS grew by 20 KiB between sessions 16 and 128 while arena bytes
in use plus free space stayed at 299,008. With the thread cache disabled
RSS held at 4,091,904 and arena bytes in use held at 118,144 over that
interval. The sanitizer reported no leaks after cleanup. This is consistent
with allocator retention in the control. The small Python driver variation
has no single established cause. All eight Chromium samples measured
1,114,112 bytes for Blood, 1,245,184 for Rapier and 67,108,864 for Recast.
Memory values vary by build and host.
