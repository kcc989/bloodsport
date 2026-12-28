# Native Detour path query

Start with [one mesh and two goals](../../examples/nav/README.md)
using `examples/nav/run.sh --first`. Set BLOOD to an absolute compiler
path or use `scripts/bootstrap.sh`.

Run the full `examples/nav/run.sh` from the repo with Linux, Blood 0.0.25, Clang 19,
Git, ar and g++ (C++17). The first run fetches Recast Navigation v1.6.0.
Set RECAST_SOURCE to an absolute path to a clean pinned checkout for offline use.
The script builds the static library, checks an isolated two-package workspace,
runs conformance tests and runs a release application. For a separate workspace,
run `packages/nav/build.sh`, include the package, grant allow_ffi and provide
bloodsport.nav.Detour at the call site as shown in the demo.

## One-shot grid

Supply one flat 1–64 by 1–64 tile of unit squares. Flags are row-major in Z,
X varying fastest. A cell passes if any include bit and no exclude bits match.
Zero blocks movement. Coordinates are half-open, so an integer edge belongs
to the cell above it numerically. Clear agent radius in your own input.
Found(n) writes n XZ corners including the start and goal (coincident points
may collapse). Other results leave the output untouched. Disconnected and
filtered endpoints report Unreachable, never a partial path.

The grid helper builds a mesh per call. The demo times 1,000 such calls.

## Persistent authored triangles

Call `build(xyz, triangles, flags)` once. Supply integer XYZ positions and
zero-based index triples as flat u16 slices. Use clockwise winding in XZ
and shared vertex indices on shared edges. One u16 flag per triangle controls
access. Supports one tile, 1–4096 triangles, at most 12288 vertices and 64
live meshes. No automated baking, slope or clearance pruning, intersection
repair, links or crowd control. Author traversable surfaces and topology
before calling. Invalid indices, zero projected area, wrong winding, duplicate
directed edges, backend failure and slot exhaustion yield None.

`mesh.nearest(filter, point, mut output)` writes one XYZ point on success.
`mesh.route(filter, start, goal, mut output)` projects both endpoints and
writes straight-path corners, including the projected endpoints. The search
uses Detour's nearest-poly vertical projection over a face and closest edge
outside it. Filter.radius is the maximum permitted distance to that projection
(0–65535 units). Use a small tolerance on slopes. Limit query coordinates to
±131070. Mask semantics match the grid. Failure leaves the output unchanged.
Corners describe intent, so sample terrain separately between turns.

Inputs are copied at build time. Mesh copies share one generation. Call
`mesh.close()` once when done. Repeated close returns false, stale queries
return Closed. Native queries and close are serialized and reuse Detour's
node pool, corridor and output scratch space. The example times one build
and 10,000 verified paths around a notch in a sloping surface.

Detour is zlib licensed. Keep the upstream License.txt when redistributing.

## Tiled Recast bake

Use `bake(config, xyz, indices, links)` with packed f32 XYZ positions and
u32 index triples, walkable faces pointing up. Transform asset vertices to
navigation space first. Baking is synchronous and copies inputs. The result
uses the same query and close calls as build. tiles() returns the populated
tile count, or zero for a closed generation.

Bake.cell and height specify horizontal and vertical voxel sizes in world
units (0.03125–8). Slope is in degrees (strictly between 0 and 90). Tile side
is 16–128 horizontal cells. Radius is 0–16 horizontal cells, clearance is
3–255 vertical cells and climb must be less than clearance. Recast rasterizes
and filters ledges, erodes by the agent radius and generates contours and
detail surfaces. Endpoints can move due to voxelization. Use an appropriate
Filter.radius when projecting input.

The adapter accepts at most 16384 vertices and 16384 nondegenerate triangles,
coordinates within ±8192, 4096 vertical cells of elevation, 64 grid tiles,
65535 walkable spans per tile and 4096 total polygons including connections.
Invalid input, exhaustion, failed construction or unattached connections
yield None. The baker processes all input triangles per rasterized tile.

Ground uses flag 1. Supply up to 256 links with unique positive IDs, nonzero
16-bit flags (default 2), a positive world-space snap radius up to one tile
width and bidirectional set to 0 or 1. Endpoints must attach to surfaces
in the same or neighboring tiles. The route filter applies to both ground
and links. Use marked_route to receive a parallel u32 array. Zero indicates
ordinary travel. A nonzero ID identifies the link at its departure corner.
The caller chooses how to reach the following corner. No movement or actor
state is managed. The native demo crosses three tiles and checks every
corner and link marker on 10000 routes.

## Optional local steering

`avoid(subject, neighbors, walls, settings)` asks DetourCrowd's adaptive
velocity sampler for one XZ velocity. Pass snapshots from your application,
including current and desired velocity and positive radius for each disc.
Use the same position units throughout, velocities per second, speed cap
0.001–8192 and prediction horizon 0.001–60 seconds. Provide up to 64 nearby
discs and 64 directed wall segments. Omit the subject from neighbors.
The adapter rejects coincident centers and zero-length walls. It returns
None for invalid inputs or sampler failure.

The caller selects neighbors, resolves existing overlaps, handles terrain
and links, integrates motion and checks collisions. This is a local
suggestion without a collision-free guarantee. The native helper allocates
temporary Detour obstacle storage per query. It retains no handles or
application state. See backends/nav-web for the optional WASM build.

The example queries two approaching discs from the same snapshot, advances
both positions in Blood with a 50 ms step, and verifies separation and
progress over 100 iterations. Timing includes the application-side update.

### Rebuilding a tiled mesh

On Linux, `mesh.obstacles(boxes)` replaces the entire set of up to 256
axis-aligned world-space boxes. Recast marks floor spans inside each volume
before applying agent radius. Include the floor height in the box. Pass an
empty list to clear. Each update synchronously rebuilds affected tiles off-lock.
Success returns a fresh generation and invalidates every copy of the old
handle. Discard cached routes then. Failure (including total coverage, a
detached link or a concurrent close) never publishes a partial mesh.

`mesh.snapshot()` returns a BSN1 bake recipe for meshes created with `bake`.
`restore(bytes)` validates and bakes a new independent handle. Direct polygon
meshes do not retain recipes. This is a rebuild format, with no native pointers
or opaque tile cache. Little-endian 32-bit words encode ASCII BSN1, coordinate
scalar count, index count, link count, blocker count, the seven Bake fields
in declaration order, xyz floats, triangle indices, links and boxes in field
order. Coordinates and radii use IEEE binary32. Counts and flags use u32.
Keep recipes from trusted sources since restore incurs the full bake cost.

`examples/nav/run.sh` restores a three-tile mesh with a directed link, closes
and reopens a crossing 50 times, and checks reachability and link identity.

### Local rebuild cost

The native baker retains immutable tile data from dtCreateNavMeshData before
Detour changes its links. On obstacle replacement it compares the clipped
voxel bounds in every tile including the Recast border. Changed masks trigger
rasterization. Unchanged tiles (including empty ones) reuse the cached build.
Each update still creates a fresh Detour mesh, copies tile bytes and rebuilds
links and query storage so concurrent searches never see a half-applied edit.
Allow memory for both generations during the swap and for pristine tile data.
`mesh.rasterized()` counts tiles sent through Recast in the current generation.
The count includes empty tiles. A no-op update still invalidates old keys.

The release demo performs 40 updates on 64 tiles, alternating placement,
repeat, move to seam and removal (1, 0, 2, 2 rasterizations). It compares eight
routes per update with a fresh BSN1 restore. All 320 paths matched exactly.
One run averaged 0.776 ms per local update versus 29.625 ms per restore,
excluding recipe export and route checks. Work depends on scene geometry.

### Caller-owned crowd scaling

`examples/nav/run.sh` also runs 50 and 200 discs across a 32-tile surface.
The application groups five agents per lane, computes an individual path
around each lane's obstacle, closes the mesh and follows the copied paths
for 260 fixed 50 ms steps. Each moving disc sees four neighbors and four
wall segments. The demo computes every suggestion before integrating any
position. It asserts lane containment, inter-disc and box clearance at each
sample and arrival for every participant. No collision solver is involved.
A game must provide its own neighbor selection, movement constraints and
physics response. Sampled separation in this fixture does not guarantee
continuous collision avoidance.

| Discs | Bake, obstacle update and routes | Suggestions | Mean step |
| ---: | ---: | ---: | ---: |
| 50 | 72.48 ms | 9,920 | 45.46 µs |
| 200 | 144.77 ms | 38,216 | 194.38 µs |

One Linux Blood 0.0.25 release run. Step timing includes integration and
assertions. Agents at their targets remain stationary and stop sampling.
Independent lanes bound neighborhood size, so these numbers do not describe
a dense unpartitioned crowd.

### Traversal policy and path detail on native Detour

Use `bake_surfaces` for triangle soup with one Surface per triangle. Area IDs
range from 0 to 62. Assign the same nonzero u16 flag mask to every triangle
in an area. Recast still applies slope, clearance and climb tests. Triangles
can overlap in XZ at different heights, including ramps. Supply the correct
world Y and a projection radius smaller than the floor separation. The
query projects within a 3D radius. This is walking-surface navigation.

`mesh.detail(filter, start, goal, crossings, costs, mut corners)` uses a
query-local list of cost multipliers indexed by area. Missing entries cost
one. Values must be finite in [1, 10000] to retain Detour's lower bound.
Use flag exclusions for prohibitions. A high cost only discourages travel.
Off-mesh links use area zero and keep their authored flags.

Choose Turns for funnel corners, Areas to add changes of area or All to
include polygon crossings. Corner.kind carries Detour bits 1 start, 2 end
and 4 off-mesh departure. Corner.area identifies the entered polygon (the
last reached polygon at the end). Corner.link is the authored departure ID
or zero. Complete(n) and Partial(n) alone write the first n corners.
A disconnected but projectable destination can yield Partial, clamped to
the last polygon reached by search. This is not a promise of a globally
nearest point. Unprojectable endpoints yield Unreachable. Existing route
and marked_route continue to reject partial results.

Surface bakes use BSN2. The BSN1 body is followed by one little-endian u32
per triangle with area in the low 16 bits and flags in the high 16 bits.
Native restore and obstacle changes preserve this data. Browser recipe
loading accepts BSN1 and BSN2. The stacked surface regression in
detail_tests.blood exercises both floors, area costs and all crossing modes.

### Temporarily closing ground areas

Call `mesh.closed_areas([1,2])` to replace the complete set of closed
ground area IDs on that mesh. Keep the returned mesh. Every success,
including a repeated set, retires the previous generation and **all**
corridors and carry candidates. On None the old generation remains live.
Use an empty u32 slice to reopen every area.

This operation changes live Detour polygon flags, keeping the authored
flags for reopening. No Recast rasterization occurs. A closed polygon
cannot pass any include mask. All ground polygons sharing the area are
affected, so assign distinct areas while baking to control stacked floors
independently. Off-mesh links retain their own flags. Keep the projection
radius below the floor spacing to avoid snapping to an open floor.

Submit at most 63 distinct IDs in 0–62. Each must occur on a current ground
polygon. An area entirely removed by erosion or obstacles cannot be closed.
The first call captures one record per ground polygon. Subsequent calls
scan those records, clear retained plans and reuse the mesh and query.
Snapshots and obstacle edits fail while any area is closed. Reopen before
editing, persist the caller's closure list separately and reapply it before
publishing a new mesh to readers. Use ordinary query filters for individual
agent permissions.

Run `examples/nav-web/portable.sh` to exercise a lower strip below an elevated
ramp. Closing the strip forces a lower-floor detour while the ramp stays
usable. Closing only the ramp restores the direct lower path. In one Linux
run 1,000 alternating changes averaged 0.194 µs native and 4.3 µs Chromium
156 per call after warmup. This small mesh had no active corridors during
timing. The benchmark excludes initial ground capture and path replanning.

### Replanning in a shared intersection

The release demo also replans every 50 ms for sixteen discs heading across
a common junction. At step 30 the caller closes its center. At step 130 it
reopens. Both edits rasterize four of sixteen tiles and retire the previous
generation. Each step queries from current positions, selects the first
leg of each complete route, samples velocities against all other discs and
applies the demo's optional contact correction. This example favors fresh
queries over path caching. The SDK does not schedule updates.

One Linux run of `examples/nav/run.sh` measured 60.9 µs per step including
route checks, steering, integration and sampled clearance. Both obstacle
updates together took 3.11 ms. Of 7,680 routes, 1,528 needed extra turns.
All sixteen discs were within 2.5 units of the junction simultaneously and
all arrived within 0.15 units. Minimum sampled pair gap was 0.001 and the
minimum obstacle gap was 0.118. Contact projection cannot guarantee
continuous separation between steps.

### Drawing live routes

On Linux, pass a caller-owned slice of DebugLine to `mesh.debug(filter,
mut lines)`. A successful Found count includes all ground polygon edges
accepted by the flag masks. Radius has no effect. Kind 0 marks a wall
and kind 1 a traversable portal. Tag is the originating polygon area.
The adapter calls Detour 1.6.0 getPolyWallSegments from
Detour/Source/DetourNavMeshQuery.cpp to split edges at tile boundaries.
Each side of a portal emits its own segment. Off-mesh connections are
excluded from this ground overlay. Use marked routes for link IDs.

Each record occupies 32 bytes in C layout, two XYZ float positions followed
by unsigned 32-bit kind and tag. The adapter counts and fills under one
generation lock with bounded stack storage. It returns BufferTooSmall
before writing if capacity is insufficient. Reuse the list until the
mesh or masks change. Pass the remaining slice to `debug_route` with
a position slice and a caller-selected ID to write kind 2 segments.
Neither helper allocates a result buffer or requires a renderer.

Run `examples/nav/view.sh` with the native prerequisites and SDL2
development headers. Space pauses, N advances one paused step, Tab
selects an actor, P hides portals and Escape exits. The example redraws
routes for the pre-integration positions on each step. It replaces the
mesh twice and highlights the current actor in yellow. The 16-disc
application owns the simulation and retains all state across calls.
The standalone SDL consumer needs no Detour headers.

For headless verification run
`SDL_VIDEODRIVER=dummy examples/nav/view.sh --check`. This checks a
pixel at the barrier center before and after removal, stale disposal,
and detour activity. One Linux release run peaked at 280 of 1,024 lines,
with extra turns on all 100 blocked frames. The 480 Blood steps averaged
89 µs including edge extraction, 16 routes, steering and contact response.
Rendering and topology changes are outside the timer.

### Local surface movement

Call `mesh.slide(filter,start,proposed,mut out)` after choosing a short
movement step. On Found(1), out[0] is the constrained XYZ position.
Detour moveAlongSurface searches connected polygons from the projected
start, respecting the flag masks. closestPointOnPoly samples the reached
polygon for height. Filter radius limits start projection only. Narrow
it to avoid snapping the start to a nearby layer. Off-mesh transitions
remain a separate application decision.

This query fits local adjustments. Its visited polygon budget is 64.
Long moves can stop short and travel around obstacles within Detour's
search neighborhood. Use route queries to choose destinations and physics
for continuous collision. Replan when an obstacle retires a handle.
A stale mesh returns Closed without touching the output buffer.

### Persistent ground corridors

Use `mesh.plan(filter,start,goal,costs)` for a complete ground path.
The result keeps a polygon corridor and the accepted starting point.
Call `corridor.follow(empty,mut corners)` to inspect it. Pass a one-element
position slice instead to propose a local move. On Found(n), corners
starts with the constrained position and ends at the goal. A short output
leaves both the previous corridor and the output intact. Call
`progress(corners[0..n],ahead)` for remaining XYZ polyline length and
a lookahead point. A distant lookahead can cut a turn. The caller chooses
how to steer and whether to shorten it.

Each mesh owns up to 256 retained corridors of 1,024 polygons each. The
plan returns None for invalid inputs, unavailable capacity, disconnection,
or a route requiring off-mesh traversal. Use detail for those transitions.
Call corridor.close when done. Closing or replacing the mesh releases all
its corridors, and old aliases return Closed. Replan on the new mesh from
the last accepted position. Changes in area preferences, goals or masks
also require a new plan. The application decides when to refresh a route
after local deviations, which can make the retained path suboptimal.

Use `mesh.try_plan` or `mesh.try_journey` with the same arguments when
the caller needs to distinguish failures. Both return `Planning`.

| Result | Meaning |
| --- | --- |
| Ready(c) | A new caller-owned corridor handle |
| Full | All 256 live slots are occupied on this mesh |
| Closed | Retired mesh generation |
| Invalid | Malformed arguments such as a nonpositive area cost |
| Unreachable | No complete permitted path or no nearby endpoint |
| BackendError | Search, polygon, ID or other backend limit or failure |

Ground paths and journeys share the pool. No plan evicts a previous one.
For replacement on the same mesh, reserve one spare slot if you need to
keep an old corridor valid until the new one succeeds. At saturation
`recover_journey` returns None without closing the old corridor. Releasing
one slot allows another request. Closing an alias of the retired corridor
cannot close its replacement. The native adapter serializes operations
with a mutex. The application must coordinate multi-call lifetimes.

#### Changing a ground destination at capacity

Use `corridor.retarget(filter,pose,goal,costs)` to replace a ground route
inside the same generation. Supply a pose confirmed by your own movement
system. The new search projects both endpoints under the given filter.
It does not validate how the body reached that pose. The adapter stages
the route, then commits it under the existing ID. All copies of that
handle see the update. The mesh can have all 256 slots occupied.

- Updated means the new path is available to follow.
- PendingPassage preserves an unacknowledged link. Finish traversal or
  explicitly abandon that journey before switching routes.
- Invalid, Closed, Unreachable and BackendError leave live paths intact.
  A new route requiring off-mesh traversal returns Unreachable.

Use `recover_journey` instead for a new handle, a topology change or a
route using links. For independent consumers make separate plans.

The release demo and portable browser test fill 256 slots, then retarget
200 from caller-supplied poses in request batches of 1, 8 and 200. Half
use a raised ramp, a quarter take a weighted detour around a strip and
a quarter cross it. The other 56 retain their original paths. Each update
includes a follow query and endpoint checks. Here is one run under
concurrent load, including browser audio stress.

| Requests per batch | Native peak / total ms | Chromium 156 peak / total ms |
| ---: | ---: | ---: |
| 1 | 0.526 / 1.136 | 3.5 / 19.2 |
| 8 | 0.166 / 0.574 | 11.9 / 32.5 |
| 200 | 0.612 / 0.612 | 21.0 / 21.0 |

These measure sequential planning bursts, excluding movement, avoidance
and rendering. Batches run back to back. The application can carry requests
to a later tick when it reaches its budget. Profile on the target device
because scheduler delays and browser warmup affect peak measurements.

The native adapter uses Recast 1.6.0 DetourCrowd/Source/DetourPathCorridor.cpp
for dtMergeCorridorStartMoved. Local moves visit up to 64 polygons and
recompute funnel corners without another global search. A Linux release
run of examples/nav/run.sh alternated 1,000 times across one seam on a
16×12 floor. Retained moves averaged 409 ns and fresh routes 1,235 ns.
These measurements depend on geometry, workload and target.

### Explicit off-mesh traversal

Use `mesh.journey` to opt in to authored links. Plain `mesh.plan` remains
ground only. Both use the same corridor handles and limits. The application
owns the following sequence.

1. Call `corridor.passage(mut info)` with at least one Passage. On Found(1),
   inspect info[0]. It contains the oriented entry, exit, authored ID and
   number of ground polygons left in this leg. ID zero means the final leg,
   with both endpoints set to the destination.
2. Follow the ground funnel up to entry. A proposed move cannot consume the
   link. Wait, animate or apply your own traversal rules outside the SDK.
3. After completing the traversal, call `corridor.acknowledge(id,tolerance)`.
   Found(1) moves the retained pose to the oriented exit. The link must be
   first after the current polygon, and the stored pose must be within the
   supplied XYZ tolerance of entry. A wrong, early or duplicate ID returns
   Unreachable. Negative or nonfinite tolerance returns Invalid.
4. Inspect the new leg. If externally displaced, call
   `corridor.recover_journey(current_mesh,filter,pose,goal,costs)`. This
   explicitly opts into links again. A fresh plan replaces the handle only
   on success. A failed recovery leaves a live old plan unchanged. After a
   topology change old aliases always return Closed, even during transit.
   Decide where to resume before requesting recovery. A blocked destination
   can return None. No automatic retry occurs.

For a physical clearance check, call
`info[0].capsule_sweeps(radius,height,via,mut out)` with intermediate XYZ
foot positions in traversal order. Entry and exit come from the directed
passage. Use empty `via` for straight motion. Allocate at least `via.len()+1`
CapsuleSweep slots. The return value is the number of translations or None
for missing links, insufficient output, nonfinite data, zero-length segments
or invalid dimensions (positive radius and full height > twice the radius).
Failure leaves output untouched. The helper takes linear time and constant
scratch space. It neither reads the mesh nor advances the corridor.

For each translation, sweep an upright capsule with the returned radius and
half_segment from origin by delta, excluding the body itself. Check the
actual pose at entry and at exit. Treat failed casts as unresolved. A clear
cast covers only the given piecewise-linear motion against that snapshot.
Repeat as needed when obstacles, body poses or topology change. Use a fresh
passage after replanning. See [Lockgate](../../examples/lockgate/README.md#off-mesh-capsule-sweeps)
for an explicit cancel and retry policy using Rapier.

For a translating obstacle, supply a predicted displacement for the same
time span as the mover to `physics.World.sweep_moving`. Rebase the query on
the current physical center. Include every relevant target in the shortlist.
If the proposed motion is blocked, check any proposed stop as well. A target
can collide with a stationary body. The [moving gate example](../../examples/lockgate/README.md#moving-gate)
compares different update intervals and prediction horizons on one link.

The native release demo in examples/nav/ferry.blood runs 12 riders in
opposing directions across a single-cabin link. The app queues arrivals
and waits 15 ticks per crossing. One run measured 355 µs for all riders
after planning with zero Blood heap allocations inside the loop. This is
a transit schedule test. It permits shared waiting positions and does
not simulate contact physics.

## Optional XZ neighbor index

Use `neighbor_index(capacity, radius)` to allocate a reusable snapshot.
It accepts 1 through 1,048,576 slots, radius 0.001 through 1,000,000 and
finite coordinates with magnitude at most 10,000,000. The index holds
positions only. The caller supplies the same slot for each agent across
rebuilds, chooses which neighbors influence steering, and owns all motion.

```blood
let .Some(index)=bloodsport.nav.neighbor_index(256,1.2) else { return false }
let hits=Vec.filled(12,bloodsport.nav.Neighbor {})
// For each snapshot, clear and insert every participating slot first.
index.clear()
for i in 0..actors.len() {
    if !index.insert(i,actors[i].position) { return false }
}
let .Some(result)=index.nearest(0,mut hits) else { return false }
for k in 0..result.written { near[k]=actors[hits[k].slot] }
```

Slots are zero-based. A duplicate or invalid insertion returns false.
Querying a missing slot returns None. A successful query skips the
subject and writes the closest in-radius slots by increasing squared
distance, breaking ties by slot even if insertion order changes.
`matches` includes any neighbors beyond the output capacity. `tested`
counts distance checks after filtering hash collisions by exact cell
coordinates. Only the written prefix is valid. Caller buffers may be empty.

The implementation adapts Bloodshot's particle hash to two dimensions.
Each cell is slightly wider than the radius to accommodate f32 rounding
on the inclusive boundary. Clear is linear in capacity. A query visits
nine chains and inserts candidates into the bounded output. Dense clusters
can still require all-pairs work. See [Lockgate](../../examples/lockgate/README.md)
for a physical crossing and measured candidate counts.

### Optional route request queue

Use `route_queue(capacity)` when a burst of destination changes would
exceed one tick's budget. Choose 1 to 65,536 caller slots. The queue
stores only slot numbers and opaque revisions. Keep poses, destinations,
filters, corridors and any physics handles in your own storage.

```blood
let .Some(q)=bloodsport.nav.route_queue(200) else {return false}
let work=Vec.filled(4,bloodsport.nav.RouteRequest {})
let old=bloodsport.nav.RouteRequest {slot:7,revision:23}
assert q.submit(old) is .Added
assert q.submit(bloodsport.nav.RouteRequest {slot:7,revision:24}) is .Replaced
assert !q.cancel(old)
let count=q.take(mut work)
assert count==1 && work[0].revision==24
```

Keep the queue and work buffer across ticks. Submit after recording the
latest destination. Repeated submissions keep the first queue position.
The last submission wins even if its revision is numerically lower.
An out-of-range slot returns Invalid. Cancel with both slot and revision.
Use a fresh revision whenever a slot is recycled. A cancellation only
affects pending work. Recheck revisions before using already taken items.

Pass a shorter slice to take fewer items. Only the returned prefix is
written. For a time budget, take one item and check your clock between
queries. A count limit cannot bound an individual Detour call. For each
request, read the current authoritative pose and use `try_plan` for a
new path or `retarget` on the same mesh. A failed retarget preserves
the existing path. The caller chooses when to retry or abandon it.
Taking a request removes it regardless of the later query result.

The queue is single-owner and preallocates one entry per slot. Submit
and cancel take constant work. Taking k requests takes O(k) work without
a full scan. See [Junction](../../examples/lockgate/README.md#four-way-junction)
for a Linux and browser application that defers creating bodies until
their route requests are served.

### Independently delivered geometry

Use `assemble_chunks` when the complete source geometry is unavailable.
The application supplies a trusted manifest, loads the requested files and
chooses when to publish. No request occurs during a query. The native and
browser hosts in [Lockgate](../../examples/lockgate/README.md#geometry-windows)
use asynchronous files and HTTP respectively.

1. Capture a fresh nonzero u64 request generation before dispatch. Cancel
   by setting the active generation to zero or superseding it. Never reuse
   a generation while an earlier response can arrive. Keep the asset
   revision separate from the request generation.
2. Select 1–64 `ChunkSpec {id,bytes,crc}` entries in strictly increasing
   nonzero ID order. Bound total bytes and parallel requests before reading.
   Concatenate the files in that order regardless of completion order.
   Supply separate output space. For N files of total size B the exact
   output length is B − 60N + 48 bytes.
3. Call `bloodsport.nav.assemble_chunks(active,delivery,revision,specs,data,mut out)`.
   Stale covers cancellation, generation mismatch and revision mismatch.
   Corrupt indicates a CRC mismatch. Invalid covers malformed records.
   Incompatible covers unsupported payloads, inconsistent grid parameters
   and conflicting flags for one area. Capacity covers exhausted geometry
   or output space. These failures leave the destination untouched.
4. On `.Ready(n)`, bake `out[0..n]` with native `restore` or browser
   `bakeRecipe` and adopt the resulting mesh. The backend still checks
   geometry, grid ranges and the 64-tile bounding rectangle, including gaps.
   Keep the old mesh until the candidate succeeds. Serialize publication
   with generation changes, checking again if the bake was asynchronous.
   Close rejected candidates. After swapping, close the old mesh and
   replan all corridors. Reserve space for both meshes during the swap.

BSC1 is a little-endian envelope containing four ASCII bytes `BSC1`,
a nonzero u32 revision and u32 chunk ID followed by a standard tagged
BSN2 recipe with local vertex indices, no links and no blockers. The u32
CRC is IEEE CRC-32 over the entire file including the envelope. This checks
accidental damage only. Authenticate the manifest and assets separately
when needed. Use identical binary bake settings in every file. Across the
selection allow at most 16,384 vertices and 16,384 triangles, or up to
462,592 input bytes including headers. The assembler rebases indices and
preserves triangle order and surface tags.

Author adjoining edges in shared coordinates. Recast sees all selected
triangles together and erodes exposed boundaries. A neighboring file can
change the raster origin, heights and connectivity. Include neighboring
geometry when border accuracy matters. For changes to the selection or
horizontal layout, rebuild the entire window. For height edits within a
stable window use the following incremental path.

### Replacing heights across seams

Pass a complete updated BSN2 recipe, for example from `assemble_chunks`.
The native handle must refer to a fully resident tagged bake. Start a
browser series with a fresh `recipeCache()` and key zero. Supply enough
budget for all columns on that first call.

```blood
let .Some(next)=mesh.replace_heights(updated,6) else {return false}
mesh=next
let rebuilt=mesh.rasterized()
```

```js
const cache=recipeCache();
let key=cache.heights(host,0,original,64);
const next=cache.heights(host,key,updated,6);
if(next)key=next;
```

* Only vertex Y values may change. Keep global minimum and maximum Y,
  XZ coordinates, grid, vertex order, indices and triangle tags identical.
  Links, blockers, temporary area closures and partial residency are
  unsupported. Start a separate bake for those changes. Never mutate
  supplied buffers during the call.
* Each triangle touching an edited vertex invalidates every XZ column
  intersecting its footprint bounds expanded by `(radius + 5) * cell`.
  This includes Recast's three border cells, erosion radius and two
  conservative cells. All floors in a touched column rebuild together.
  Large triangles can invalidate the whole window. Both backends compare
  the old and new inputs directly, without trusting caller dirty bounds.
* Budget 0–64 counts rasterizations. Checking footprints can visit up to
  16,384 triangles times 64 columns. Reconnecting the Detour mesh still
  touches every resident column. Keep space for a candidate and the live
  mesh until publication. An identical recipe costs zero rasterizations
  and still retires the previous generation on success.
* Native failure returns None. Browser stale keys return zero, incompatible
  data and budget overflow can throw. Keep the previous key on either
  failure. The default update retires every corridor and requires fresh
  plans from measured poses. Release the last browser key and
  clear its cache when finished. The SDK does not adjust physics bodies
  or colliders. See [the replay](../../examples/lockgate/README.md#height-edits-at-chunk-boundaries).

### Claiming routes after a height change

For a fixed destination and filter, use
`mesh.replace_heights_selective(updated,budget)` on native or pass
`true` as the fifth argument to `cache.heights(host,key,updated,budget,true)`
in the browser. Hold the old route IDs and mesh key until claims finish.
All old handles close on publication, including routes eligible for transfer.

* Call `next.carry(old_corridor)` on native or
  `nav_web.carry(next_key,previous_key,old_id)` in Blood WASM. A new
  corridor or positive ID is a single-use transfer. Replan on None or a
  nonpositive result. The next successful edit drops unclaimed candidates.
* The same [ground verification](#keeping-direct-corridors-across-a-blocker-edit)
  as for blocker edits applies. Cached column identity and Detour reference
  bases must match along the entire remaining path. Every directed edge
  must still exist in the newly linked mesh, with permitted polygons and
  a direct funnel. A new matching numeric ID alone is insufficient.
  Editing either deck invalidates both decks in every rebuilt column.
* A successful transfer verifies continued validity of a projected path.
  It does not establish optimality. Ask for a fresh plan if opening a
  shortcut should change the route or the actor needs a new projection.
  Routes with explicit area costs and journey plans are never candidates.
  Height edits reject recipes containing off-mesh connections.

[The two-deck replay](../../examples/lockgate/README.md#transferring-routes-on-two-decks)
checks these conditions and compares all 200 bodies to a full rebuild.

### Streaming individual tiles

Start from a complete BSN1 or BSN2 recipe. Pass the **entire desired
resident set** at each update. Cell coordinates are zero-based X and Z
relative to the minimum XZ of the recipe. One side is `tile * cell` world
units. A coordinate includes all floors in that column. It stays stable
for the recipe even when Detour assigns different internal polygon numbers.

```blood
let a=bloodsport.nav.TileCoord {x:0,z:0}
let b=bloodsport.nav.TileCoord {x:1,z:0}
let c=bloodsport.nav.TileCoord {x:2,z:0}
let .Some(mesh)=bloodsport.nav.restore_tiles(bytes,[a,c],2) else {return false}
defer {let _=mesh.close()}
let .Some(joined)=mesh.stream([a,b,c],1) else {return false}
mesh=joined
```

* Supply 1–64 distinct in-bounds cells and a change budget of 0–64.
  Each activation and eviction costs one, so swapping cells costs two.
  Cold loading charges one per requested cell. A cached empty cell counts
  toward residency even though `tiles()` counts only populated tiles.
* New cells use the original neighboring geometry for the Recast border.
  Unchanged resident cells reuse pristine bytes. Evicted cells lose their
  cached data. Re-entry requires rasterization. Read `rasterized()` on
  success. The caller decides when to request changes. Queries never page
  in a destination.
* Success retires the old mesh generation and every corridor. Replan
  from a measured pose. Failure returns None and leaves the old generation
  usable. Requests without any walkable polygon or with a detached authored
  connection fail. Keep **all** link endpoints attached. Reopen temporary
  area closures before streaming. Blocker edits preserve the active set.
* Keep the recipe and cell list separately. Native snapshot refuses a
  partial window because BSN recipes do not encode residency. With a small
  projection radius, an unloaded destination yields Unreachable. With both
  endpoints loaded but disconnected, detail can return Partial, while
  route requires a complete path.

This streams rasterization and Detour residency from in-memory geometry.
The 64-cell limit applies to the whole source grid. The baker still reads
the complete recipe and visits every source triangle for each new tile.
Publication constructs a second mesh, copies the retained tiles and
reconnects the active set, so peak storage includes both generations.
The change budget bounds tile churn, excluding relinking and query setup.
No file I/O, background work or eviction policy is implied.

Run `examples/nav-web/portable.sh` for the [browser equivalent](../../backends/nav-web/README.md#streaming-individual-tiles)
and native comparison. The 4 × 3 fixture streams three cells in a row,
then adds and removes the missing fourth. Both floors stop at X 4 before
activation and reach X 14 afterward. The upper ramp rises from Y 5 to 9.
The benchmark alternates 30 activations and 30 removals and separately
builds the full 12-cell geometry 30 times. These operations have different
resident sizes and different amounts of rasterization. On Linux, mean
change versus full bake took 112 vs 3,968 µs native and 1,358 vs 7,453 µs
in Chromium 156. A second run using the installed kit during concurrent
builds measured 192 vs 4,279 µs and 3,082 vs 24,377 µs respectively.
The browser cache reported 3,024 bytes for its sparse source prefix and
tile payloads. These measurements exclude path queries and physics.

### Bounding dirty tile work

Use `mesh.obstacles_bounded(boxes,budget)` for a complete blocker list
and a rasterization limit of 0–64 tiles. A zero budget permits only
cache hits. Before starting a tile beyond the limit, the adapter discards
the candidate and returns None. This also covers invalid input or build
failure. No rejected candidate retires the original generation. Success
returns a new handle and invalidates every previous corridor even when
all tiles were reused. Read `rasterized()` on that new mesh.

The [browser cache](../../backends/nav-web/README.md) accepts the same
limit as the second argument to bake. Browser overlap tests are more
conservative than native voxel masks. Set the limit for your backend.
This bounds rasterization, excluding work to compare masks, copy clean
tiles and link the complete mesh. A rejected build can still spend the
full budget. Repeating it does not accumulate partial progress.

### Keeping direct corridors across a blocker edit

Use `old.obstacles_selective(boxes,budget)` to opt in. Failure leaves the
old generation usable. After success update your mesh handle and, for each
unchanged target and filter, call `next.carry(old_corridor)` once. Store
the returned fresh corridor or queue a new plan from the current pose on
`.None`. Every old handle is closed, including copies and successfully
transferred routes. Keep the normal bounded update for full invalidation.

A candidate must be a ground plan with an empty cost table and at most two
funnel points. Every polygon must still occupy the same immutable cached
tile with the same reference base. Detour reconnects the tiles, then the
adapter checks the filter, every directed portal and the new funnel without
an A* search. An empty tile can shift the numbering of untouched tiles.
Even a matching polygon number alone proves nothing. A change to any tile
along a route, including the rasterization border, can force replanning.

The guarantee is continued traversal of the stored projected route.
Replan for changed targets, moved actors requiring reprojection, new costs,
links, changed permissions or a requirement to select the globally preferred
route again. All journey plans, explicit weights and bent paths fall back
to the caller. A new route could otherwise benefit from a distant shortcut.

The update scans up to 256 live paths of up to 1024 polygons each, under
the native publication lock. The tile budget limits rasterization only.
At most 256 candidates live alongside the usual 256 active slots. Claim
them before the next edit or close, which discards all unclaimed candidates.
No candidates survive serialization. The grid demo compares carried points
with fresh full builds across 40 changes and removes an entire tile to
check renumbering. The island demo checks a pending link separately.
See [Lockgate](../../examples/lockgate/README.md) for a physical crowd.

## Agent sizes in world units

Use `Bake.for_agent` to build a distinct clearance profile on a shared
grid. For an upright capsule, height includes both hemispheres. Add any
safety margin in your application before calling the helper.

```blood
let grid = bloodsport.nav.Bake { cell:0.125, height:0.0625, tile:64 }
let agent = bloodsport.nav.AgentSize { radius:0.66, height:1.43, climb:0.125 }
let .Some(cfg) = grid.for_agent(agent) else { return false }
// cfg.radius == 6, cfg.clearance == 23, cfg.climb == 2
```

The helper keeps the grid's cell size, vertical resolution, slope and
tile size. It replaces the three agent fields. Radius and clearance
round up with a minimum clearance of three cells. Step height rounds
down. Nonfinite or unsupported sizes, negative radius or climb, zero
height and climb at least as high as the body fail. Radius may be zero
for an uninflated bake. Dimensions that would require over 16 radius
or 255 clearance cells fail without silently reducing the agent.
Comparisons use the represented f32 inputs, promoted before multiplying
by cell counts. For example, the f32 value 0.3 slightly exceeds three
f32 cells of 0.1 and therefore consumes four. Binary fractions give
predictable exact boundaries.

Call `bloodsport.nav.set_recipe_agent(mut data, agent)` on a private copy
of a BSN1 or BSN2 snapshot to prepare another size on either host. It
checks header bounds and section lengths before editing the three words
at offsets 36–47. Failure leaves the buffer untouched. Triangle data,
permissions, blockers and off-mesh links stay unchanged. The geometry
still requires validation by `restore` or the browser's `bakeRecipe`.
A changed profile requires a fresh bake and may leave no valid path
or disconnect a link. The edit never modifies an existing mesh or
corridor. Keep the old handle until the new bake and queries succeed.
Use a separate cache for each profile when alternating sizes.

Projection tolerance in `Filter.radius` only limits endpoint snapping.
Obstacle avoidance radius affects local steering. Neither overrides
the baked clearance or tests that a body fits through an authored link.
Check contacts in the application's own physics integration, especially
near voxel boundaries. The [Lockgate clearance test](../../examples/lockgate/README.md#capsule-clearance-profiles)
compares four size choices against real Rapier bodies.

### Optional signed speed limits

`SpeedLimits {speed,acceleration}` takes positive finite magnitudes in world
units per second and units per second squared. `limits.advance(current,
requested,dt)` limits the requested signed speed, then changes measured
speed by at most acceleration × dt. An existing overspeed state can take
several steps to settle. Pass a positive step duration in seconds.

`limits.stop_distance(current,dt,budget)` sums travel magnitudes while
requesting zero until stopped. Each fixed step applies the new velocity
before integrating position. Include the final zero-speed step in the
budget. Both helpers return None on invalid inputs. The distance helper
also returns None on exhausted budget, overflow or stalled progress. Work
is linear in steps up to the caller's budget with constant scratch space.
This estimate excludes reaction delay, contacts and external forces.

[Lockgate braking](../../examples/lockgate/README.md#braking-and-recovery)
compares forecasts to measured Rapier motion. The application owns the
speed target, cancellation, retreat and subsequent replan.

### Scheduled moves between stops

Use `limits.rest_leg(distance,dt,ramp)` to request a signed displacement
over exactly `2*ramp` fixed ticks. This optional scalar helper assumes
initial rest. Apply `leg.velocity(tick)` before each step starting at tick
zero. The speed weights rise from 1 through ramp then fall from ramp−1 to
zero. Their sum is ramp². An infeasible peak speed or acceleration,
invalid input or unrepresentable nonzero increment returns None. Velocity
returns None outside the leg. Both operations use constant time and space.

Treat dimensions as f32 values, allow rounding tolerance and check measured
poses. For a vector speed limit use the signed velocity along a unit direction.
The [obstructed retreat](../../examples/lockgate/README.md#obstructed-retreat)
uses one axis at a time. The caller checks the path, chooses alternatives
and decides how to respond when none is available.
