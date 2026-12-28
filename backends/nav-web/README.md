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
