# Native Detour path query

Run `examples/nav/run.sh` from the repo with Linux, Blood 0.0.25, Clang 19,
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
