# Native Detour path query

Run `examples/nav/run.sh` from the repo with Linux, Blood 0.0.25, Clang 19,
Git, ar and g++ (C++17). The first run fetches Recast Navigation v1.6.0.
Set RECAST_SOURCE to an absolute path to a clean pinned checkout for offline use.
The script builds the static library, checks an isolated two-package workspace,
runs conformance tests and runs a release application. For a separate workspace,
run `packages/nav/build.sh`, include the package, grant allow_ffi and provide
bloodsport.nav.Detour at the call site as shown in the demo.

Supply one flat 1–64 by 1–64 tile of unit squares. Flags are row-major in Z,
X varying fastest. A cell passes if any include bit and no exclude bits match.
Zero blocks movement. Coordinates are half-open, so an integer edge belongs
to the cell above it numerically. Clear agent radius in your own input.
Found(n) writes n XZ corners including the start and goal (coincident points
may collapse). Other results leave the output untouched. Disconnected and
filtered endpoints report Unreachable, never a partial path.

The adapter builds and releases a Detour mesh and query on each call. It has
no persistent handles, actor state, background work or retained pointers.
No triangle baking, persistent tiles, nearest projection, links, crowd or
browser support yet. The demo measures the mean of 1,000 builds plus queries
and assertions on six cells. This does not predict large mesh performance.

Detour is zlib licensed. Keep the upstream License.txt when redistributing.
