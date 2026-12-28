# Blood browser navigation

Run `examples/nav-web/run.sh` from the repository with Blood 0.0.25
(`scripts/bootstrap.sh` or absolute BLOOD), wasm-ld, npm, Python Playwright
and Chromium. The script uses an isolated WASM workspace and locked npm ci.
The browser loads only local files via Playwright. The fixture bakes a U
and a disconnected island with Recast, then runs 1,000 exact route checks
from Blood WASM through Detour WASM. It also tests projection, masks, invalid
input, short output, partial rejection and stale keys.

Initialize recast-navigation with `await init()` in your JavaScript host.
Create a `navigationHost(() => instance.exports.memory)` before instantiation
and supply its imports under env. Transfer a live, exclusively owned Recast
NavMesh with `host.adopt(mesh)`. Pass the returned number as the key for
`nav_web.Mesh` in the same WASM instance. Never call methods on the transferred
JS mesh or adopt it again. Close once through Blood or use host.closeAll()
before discarding the instance. Non-recycled keys are scoped to a host.
The owner chooses geometry, baking parameters, coordinate scale and timing.

`Mesh.search` takes one XYZ triple for nearest projection or two for a route.
Pass a caller-owned output slice of packed XYZ triples. The radius bounds
both endpoint projections. Detour include/exclude flags filter baked polygons.
Only a complete route writes output. A positive result counts triples, zero
means no match or route, -1 invalid input, -2 insufficient capacity, -3
backend limits or failure, and -4 released or unknown key. Queries use a
4096-node pool and cap corridors at 4096 polygons. The JS wrapper allocates
temporary arrays. This bridge does not implement crowd control or background
baking. See proof.mjs for loader, ownership and Blood allocation details.

## Tiled paths and off-mesh markers

Adopt a Recast tiled mesh as for a single tile. Assign each off-mesh
connection a unique nonzero userId and a flag mask before baking. Supply
two endpoint XYZ triples, packed XYZ output and a parallel u32 buffer to
`nav_web.Mesh.marked`. A successful result writes one marker per corner.
Ground markers are zero. A positive marker is the userId of the link
departing that corner. The application chooses whether and how to cross.
Insufficient marker space returns -2 without writing either output.
See the bs_web_nav_marked_query call in examples/nav-web/proof.mjs.

The browser fixture uses the native demo's triangle positions, voxel size,
three populated tiles and connection 42. It verifies the full XYZ path,
marker order, one-way and two-way routes, excluded link, tile seam and
projection boundary. JS supplies the bake through generateTiledNavMesh.
The browser wrapper does not perform the native baker's input validation.

## Portable snapshot steering

The npm wrapper exposes the crowd manager but lacks the standalone adaptive
velocity sampler. Build just that sampler from the same pinned Recast 1.6.0
source as native with WASI SDK 25. On Linux x86-64, install the official
wasi-sdk-25.0-x86_64-linux.tar.gz (SHA-256
52640dde13599bf127a95499e61d6d640256119456d1af8897ab6725bcf3d89c),
set WASI_SDK_PATH to the extracted directory and run
`examples/nav-web/steering.sh`. This separate proof needs Clang, Blood
0.0.25, wasm-ld, Python Playwright and Chromium.

The script builds native and WASM versions of the same Blood application
step. A native Recast bake creates four tiles and queries eight cross-tile
paths. Both targets receive the resulting desired velocities and the same
position snapshots. Each step samples all seven neighbors for each disc.
The caller updates positions only after all eight suggestions succeed.
The test compares all positions and velocities across 100 steps, checks
progress, separation and speed, and rejects calls after kernel disposal.

For an application, build target/avoid.wasm with build-steering.sh after
packages/nav/build.sh. Stage nav.blood and avoidance.blood with the optional
package.web manifest as shown in steering.sh. Supply the imports from
`await steeringHost(wasmBytes, () => instance.exports.memory)` under env.
Call close() after the last query. The bridge reserves one scratch block in
the separate kernel memory, copies snapshots per call and transfers only
the resulting velocity back to Blood. This WASM package supports avoidance
only. Use nav_web separately for mesh queries. No WASI host imports are needed.

### Updating topology

Build the replacement with the pinned Recast generator first. For example,
remove the triangles under a closed door from the input geometry. Then call
`host.replace(unsignedKey, replacementMesh)`. A stale key returns zero and
the caller keeps ownership. Duplicate adoption throws before removing the old
mesh. Success transfers ownership, destroys the old query and mesh, and returns
a new key. Update the application's mesh handle and invalidate cached paths.
Queries through the old key report Closed. The caller chooses when to rebuild.

`host.snapshot(unsignedKey)` returns a copied Uint8Array from the upstream
exporter, or null for stale keys. Only load trusted, intact snapshots with
the matching recast-navigation version using `importNavMesh(bytes).navMesh`.
The upstream importer reads native layout and does not validate arbitrary
data. This browser cache is separate from the Linux BSN1 source recipe.
Keep original geometry for changes and cross-version rebuilds.

A Chromium 156 run of `examples/nav-web/run.sh` measured 3.7 ms for export,
rebake with a crossing removed, replacement, import and restoration including
route and ownership checks. The three-tile snapshot was 1,872 bytes.

### Rebuilding Linux BSN1 recipes in the browser

Run `examples/nav-web/portable.sh` with the browser dependencies above and
the native prerequisites in packages/nav. A native Blood release library
exports a 232-byte recipe and a 256-byte variant with a crossing blocked.
Chromium regenerates both using Recast, queries through Blood WASM and
checks exact corners, link ID, direction, flags, obstacle disconnection,
stale aliases and refusal of malformed recipes and detached links.
One Chromium 156 run took 6.8 ms for both builds and their route checks.

To integrate, run `python3 prepare-generator.py` alongside the locked
node_modules after npm ci. This writes a separate recipe-generator.mjs,
leaving the installed generator unchanged. It checks the upstream file
hash, passes blockers to markBoxArea before erosion and propagates tile
failures. Keep its MIT notice. Serve it next to recipe.mjs with the same
core dependency as the host. After Recast init, pass trusted native
`Mesh.snapshot()` bytes as a Uint8Array to `bakeRecipe(bytes)`. Transfer
the returned mesh to host.adopt or host.replace. Handle thrown errors
before replacing the old handle.

The staged tiled generator releases the owning WebIDL grid result,
build and per-tile configurations and navigation parameters on its
success and failure cleanup paths. In recast-navigation-js 0.44.0,
`packages/recast-navigation-wasm/src/Recast.h` allocates the grid result.
The core JS constructors allocate configs and parameters. Detour copies
the parameter struct during initialization. Borrowed links and polygons
belong to their mesh. Never pass them to `Raw.destroy`. The
[Lockgate profiler](../../examples/lockgate/README.md#worker-heap-snapshots)
covers repeated success and budget refusal in an isolated worker.

BSN1 describes geometry and settings. The default bakeRecipe is synchronous,
reprocesses all tiles and uses a different upstream Recast revision.
Rounding and generator defaults can produce different polygons for other
scenes. Keep authoritative gameplay decisions with the application.
The JS host snapshot remains an upstream binary for same-version use only.

### Local obstacle updates

For repeated BSN1 edits create a `recipeCache()` and call `cache.bake(bytes)`
for each generation. Transfer the result to host.adopt or host.replace only
after success. Old meshes and cache storage have independent lifetimes.
`cache.clear()` drops the source prefix and pre-link tile bytes.
`cache.stats()` reports rasterized count, total tile slots and retained
binary bytes, excluding JS objects, mask strings and the live WASM mesh.

Any geometry, settings or link edit invalidates every tile. Obstacle changes
rerasterize tiles intersecting an added or removed box in XZ, including a
conservative margin for agent radius, tile borders and rounding. Every build
still copies geometry, rebuilds the triangle index, and relinks Detour tiles.
Failed builds do not publish partial cache entries. A cache is scoped to the
loaded Recast build and must never be persisted as a portable recipe.

One Chromium 156 run of `examples/nav-web/portable.sh` averaged 2.52 ms
for cached replacement versus 48.2 ms for a fresh build and adoption over
12 edits on a 64-tile surface. Placement, repeat, seam move and removal
rebuilt 1, 0, 2 and 2 tiles respectively. All 96 routes matched fresh
queries exactly. The final cache held 34,904 bytes of binary data.

### A congested crossing

`examples/nav-web/steering.sh` also runs 16 discs in four converging groups
over 480 fixed 50 ms steps. Everyone sees all other discs. The app supplies a
temporary square obstacle on steps 30–129 and integrates suggestions. It runs
a second time with its own optional position projection after each step.
The projection uses up to eight passes, equal disc displacements and a
conservative expanded box. This is example policy. It does not handle
continuous collision detection, friction, momentum or arbitrary geometry.

All 16 discs came within 2.5 units of the center simultaneously and all
arrived within 0.15 units of their destinations. Negative gaps mean overlap.
A local Linux/Chromium 156 run measured these minimum sampled surface gaps
and step times, including integration and trace writes.

| Mode | Pair gap | Box gap | Linux | Chromium |
| --- | ---: | ---: | ---: | ---: |
| Steering | −0.0803 | −0.2334 | 67 µs | 144 µs |
| Steering and projection | 0.00099 | 0.00093 | 60 µs | 91 µs |

The maximum observed coordinate difference was 0.000023. Projection counts
differed (3,696 native, 3,728 browser). The fixture checks coordinate
tolerance and clearance independently. Times are single runs with different
trajectories and warmup, so they do not isolate the cost of collision response.

### Layered surfaces and route metadata

The same portable.sh run also rebuilds a 376-byte BSN2 native recipe.
The staged generator associates ordered vertex index triples with their
area after Recast slope classification, then assigns polygon flags. Avoid
repeating a triple with different tags. Cache keys include surface data.
Changing a tag rebuilds every tile, while changing only boxes stays local.

Pass two XYZ triples to Mesh.detail. Crossing mode 0 selects turns, 1 adds
area changes and 2 includes every portal. Supply up to 64 area costs from
1 to 10000, indexed by area. Omitted costs reset to 1 on every call.
Allocate three f32 coordinates and three u32 metadata words per corner.
Metadata carries Detour flags, entered area and off-mesh ID in that order.
A positive count means complete. For a result below -10000 decode the
partial count as -10000 minus the result. Its last corner lies on the
last reachable polygon. Plain search and marked still return zero for
disconnected routes. Short output returns -2 without writing either array.

Chromium 156 verified four area corners across a strip, a detour at cost
20 or with the strip excluded, a rising ramp above that floor and partial
termination on the lower floor. The 16,384-node query budget allows four
entry states for each of the 4,096 polygons admitted by recipe loading.

The portable demo also tests slope filtering on the same authored ramp
(rise 4 over run 16, about 14.04°). Run `examples/nav-web/portable.sh`.
The native Blood demo emits BSN2 recipes with limits of 13° and 15°,
then restores each and samples the floor and ramp at 49 XZ locations
spaced 0.25 units apart, including the seam at X=8. The lower floor
remains walkable in both cases. At 13° no upper projection succeeds.
At 15° every upper height must be within two height cells of the plane.

Chromium rebuilds in order 13°, 15°, 13° through a single recipe cache.
Each change must rerasterize every tile. All 294 queries matched the
native hit status and projected heights within 0.0001 units in Chromium
156. This exercises a tagged inclined plane above a floor. Use your own
geometry to check steps, winding, clearance and agent dimensions.

### Debug overlays and the Crossings viewer

Mesh.debug writes the native 32-byte DebugLine layout, six XYZ floats
followed by kind and area as two u32 values. Use the returned count,
including zero for no matching ground polygons. Errors include -2 for
short output (no writes), -3 for more than 14 portal intervals on a
single edge and -4 for a retired key. The pinned WebIDL module does
not expose getPolyWallSegments. The host reads Detour neighbor flags
and link limits, then splits tile edges at accepted portals. The browser
uses short-lived JS wrappers during a two-pass extraction. Cache lines
until topology or flag masks change. Off-mesh edges are omitted.

The portable.sh proof compares native and browser line multisets at
1e-4 coordinate tolerance under three masks for the open, blocked and
stacked native recipes. It also checks short output and stale keys.

Build the interactive sample with the same prerequisites as steering.sh
and portable.sh. From the repository root run

```sh
examples/nav-web/viewer.sh
python3 examples/nav-web/check-viewer.py
python3 -m http.server 8100 --bind 127.0.0.1 --directory target/nav-viewer
```

Open http://127.0.0.1:8100/ to inspect routes. Choose the elevated ramp
or the ground, change traversal cost or toggle the ground barrier. Click
a participant to highlight its route. Restart resets simulation time.
The application replans six routes every 50 ms, chooses a passing offset
for one direction near the narrow gap, asks the Blood steering demo for
velocities and projects each move to the selected surface. This is a
steering illustration with no pairwise collision guarantee. Layer and
topology edits reset actors and invalidate the geometry overlay.

One Chromium 156 run simulated 960 steps per layer with the barrier
enabled and strip cost 20. The ground produced 82 edges, 10 arrivals and
0.254 ms per step. The ramp produced 50 edges, 24 arrivals and 0.142 ms
per step. Goals reverse on arrival. All 11,520 requests returned routes.
Timing includes canvas command submission and excludes display refresh.

Mesh.slide accepts two XYZ triples and writes a single constrained XYZ.
It shares native slide semantics and the 64-polygon visited budget. The
Crossings viewer submits the old and proposed positions after steering,
then accepts the result on the final reachable polygon. The browser
binding allocates temporary WebIDL storage for the visited list.

### Retaining ground corridors

Enable **Retain routes** in Crossings to keep one corridor per agent.
Changing costs or goals explicitly drops the corresponding plans. Replacing
the topology retires the whole set. The application plans again on demand.
The Chromium check also runs 960 steps with retained paths, a closed
barrier and cost 20. It recorded 10 arrivals and zero missing routes.

Call bs_web_nav_plan_query with the mesh key, masks, projection radius,
two XYZ triples and optional dense costs. Keep a positive ID with its key.
Zero means no complete ground path. Call bs_web_nav_follow_query with
key, ID, either zero or three proposed coordinates and the XYZ output.
It returns a corner count. A short buffer returns -2 without committing
a move. An expired mesh or ID returns -4. Use bs_web_nav_forget_query
to release a plan. Limits match the native 256 plans per mesh and 1,024
polygons per plan. Plan, journey and recovery now return -5 when
all 256 slots on the destination mesh are occupied (previously -3).
The -3 status still covers backend and search limits. A full pool
preserves all live handles. Release one before retrying or keep a
spare for replacement. A failed recovery never frees its source.

To change a ground goal at capacity call `bs_web_nav_retarget_query` with
the key, existing positive route ID and remaining plan arguments. Pass
the current pose and new goal as the two XYZ triples. Success returns the
same ID. All aliases see the change. Failure preserves the old route.
Pending links return -6. No complete ground route returns zero. Other
errors follow plan_query. See the [burst measurements](../../packages/nav/README.md#changing-a-ground-destination-at-capacity).

The WebIDL module exposes polygon refs, moveAlongSurface and the funnel.
The host merges the visited prefix with the retained suffix following
Detour 1.6.0 dtMergeCorridorStartMoved. The portable.sh short seam
benchmark in Chromium 156 measured 17.4 µs retained versus 14.2 µs
replanned over 1,000 moves. JS arrays and WebIDL transfers add overhead.
Choose based on measurements on your own paths.
A repeat in the shared environment measured 17.0 µs retained and 43.5 µs
replanned. The reversal in timing order makes a general speedup claim
inappropriate for this small case.

### Explicit link crossings

Use bs_web_nav_journey_query with the same arguments as plan_query.
Follow stops at the next departure. Pass one 32-byte record to
bs_web_nav_passage_query for six f32 entry and exit coordinates followed
by the u32 link ID (zero on the final leg) and remaining ground polygon
count. The endpoints come from Detour getOffMeshConnectionPolyEndPoints
and follow the planned direction.

After the app completes the crossing, pass key, route ID, link ID and XYZ
tolerance to bs_web_nav_ack_query. Success is 1. A mismatched or premature
acknowledgement returns 0 and stale handles return -4. For displacement
or a new mesh, call bs_web_nav_recover_query with the old key and ID
followed by the new journey arguments. A positive result is the new ID.
A failed request preserves an existing live plan.

portable.sh also tests one-way restrictions, reverse boarding, premature,
duplicate and stale acknowledgements, a blocked recovery and reopening.
The Chromium 156 queue run completed 12 opposing riders in 17.9 ms with a
peak of 10 waiting. Timing excludes planning and includes test assertions.
The browser binding creates temporary arrays and wrappers during movement.

### Tile rasterization limit

`recipeCache().bake(bytes,budget)` accepts an optional integer 0–64,
default 64. Zero permits cache hits only. Keep the cache across builds.
If another dirty tile would exceed the budget the generator releases
the candidate and throws an Error with message
`Tile rasterization budget exceeded`. Cached tiles and stats remain at
the last successful bake. Pass a successful candidate to host.replace
to retire the old generation. The limit covers rasterizations only.
Cache comparisons, copying and linking still scale with mesh size.

### Selective replacement

For direct unweighted ground routes use the same trusted `recipeCache()`
for both generations. Bake with `const mesh = cache.bake(bytes, budget)`,
then call `const next = host.replaceSelective(key, mesh, cache)`. Use
freshly baked, unmodified meshes. A bad key returns zero without adopting
the mesh. On successful replacement every old ID is closed. For unchanged
goals and filters call `nav_web.Browser.carry(next,key,id)` in Blood or
`api.bs_web_nav_carry_query(next,key,id)` from JS. Store only a positive
result. Zero means no candidate, -4 a stale or unrelated generation,
-5 live pool full and -3 ID exhaustion. Only a successful call consumes
the candidate. All unclaimed candidates expire on replacement or close.

The cache associates mesh objects with immutable per-tile tokens through
weak keys. Clearing it, changing the source prefix (including links or
tags), or using a different cache prevents transfer. Empty tiles created by
blockers skip Detour data creation and still participate in cache checks.
The [native eligibility rules](../../packages/nav/README.md#keeping-direct-corridors-across-a-blocker-edit)
also apply here. Use `host.replace` for full invalidation. Never share IDs
across hosts. Candidate validation is synchronous and adds work to the
replacement even if no candidates are claimed.

### Live area closures

`nav_web.Mesh.closed_areas(ids)` accepts the same complete ground area
list and has the same [generation rules](../../packages/nav/README.md#temporarily-closing-ground-areas)
as native Blood. The WASM export `bs_web_nav_areas_query(key,ptr,count)`
takes u32 IDs in Blood memory. Keep the returned unsigned key on success.
Zero means rejection. The host captures the original Detour ground flags
and restores them when reopening. No tiles are regenerated.

While any area is closed, host.snapshot returns null and host.replace
and host.replaceSelective return zero. A refused candidate remains owned
by its caller. Reopen with an empty list before attempting replacement.

### Streaming individual tiles

Use one private recipe cache per streamed mesh and call from the host.
Run routes through the existing Blood browser API with the returned key.

```js
const cache = recipeCache();
let key = cache.stream(host, 0, bytes, [[0,0],[2,0]], 2);
if (!key) throw Error("Initial window rejected");
try {
  const next = cache.stream(host, key, bytes, [[0,0],[1,0],[2,0]], 1);
  if (next) key = next;
  // Issue new Blood queries on key. Never reuse the old corridor IDs.
} finally {
  api.bs_web_nav_close(key);
  cache.clear();
}
```

Coordinates are XZ pairs relative to the recipe minimum. Pass the full
desired set, including previously resident cells. Zero starts a new
stream on a fresh cache. Stale ownership or a refused host replacement
returns zero. Invalid sets, budget failures and bake errors throw.
Neither rejection publishes the staged cache or retires the live mesh.
Track the last successful key and list yourself. Close and clear before
changing geometry or switching management modes. A generation-changing
operation outside this stream, including an area closure, ends its ability
to replace that key. `clear()` alone does not close a live mesh.

The integer budget 0–64 independently caps the number of changed cells
(added plus evicted) and the number of rasterizations. A changed blocker
can require rasterizing an already resident tile. The geometry, grid,
connections and surface tags must remain identical. At most 64 source
grid cells are supported. Only requested cells enter the tile cache.
`stats().bytes` counts the source prefix and retained tile payloads,
excluding live Detour storage, scratch, object overhead and caller data.

As with [native streaming](../../packages/nav/README.md#streaming-individual-tiles),
a partial window still consumes the complete source recipe. The JS
generator builds a source triangle index and relinks all resident tiles
on each update. It skips Recast rasterization for omitted cells. Browser
binary snapshots contain only currently loaded Detour data. Keep the
portable recipe and resident list for a restart.
