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
