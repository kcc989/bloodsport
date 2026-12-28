# Navigation for JavaScript pages

Use this package only for a page that has no Blood game code. It gives
JavaScript the functions of [bloodsport.nav](../../packages/nav/README.md) in
one WebAssembly file. The file has no imports, so it needs no npm package and no
host script. A Blood game calls bloodsport.nav directly, in the browser too.

```sh
blood build nav_web --target wasm32-unknown-unknown --release --emit cdylib -o nav.wasm
```

[client.mjs](../../examples/nav-web/client.mjs) has small helpers for memory and
arguments. Copy what you need. [exports.blood](exports.blood) describes each
function. [proof.mjs](../../examples/nav-web/proof.mjs) calls all of them.

## Rules

- A mesh is a u64, which JavaScript sees as a `BigInt`. Zero means failure.
- A list is an address in WebAssembly memory and a count of items. A position is
  three floats and is one item.
- Memory can grow in any call. Make a new typed array view after each call.
- A call that changes a mesh returns a new mesh and closes the old one. Drop the
  old corridor numbers too, or move them with `bs_web_nav_carry`.
- A failed call returns zero and keeps the old mesh.
- Call `bs_web_nav_close` when you are done with a mesh.

Results below zero have these meanings:

| Result | Meaning |
| ---: | --- |
| -1 | Invalid input |
| -2 | The output list is too short. Nothing was written |
| -3 | An internal limit or failure |
| -4 | The mesh or corridor is closed |
| -5 | All 256 corridors of the mesh are in use |
| -6 | A jump is not finished |

A detail query for a goal that cannot be reached returns -10000 minus the number
of corners up to the nearest reachable point.

## Meshes

Make a mesh from a recipe. `Mesh.snapshot()` in Blood writes the same recipe
format, so a native tool can prepare it. The [recipe format](../../packages/nav/README.md#rebuilding-a-tiled-mesh)
is geometry and settings, not a baked mesh, so it stays valid between versions.

A page and a native program give the same results for the same recipe, to the
last bit. Before, the page used recast-navigation-js, where they
could differ. That adapter, its `host.mjs`, `recipe.mjs` and npm packages are
removed. To move old code:

| Before | Now |
| --- | --- |
| `navigationHost`, `host.adopt(mesh)` | `bs_web_nav_restore(recipe)` |
| `recipeCache().bake(bytes, budget)` and `host.replace` | `bs_web_nav_obstacles(mesh, boxes, budget, 0)` |
| `host.replaceSelective` | the same call with a last argument of 1 |
| `cache.stream` | `bs_web_nav_stream` |
| `nav_web.Mesh`, `nav_web.Browser` in Blood | `bloodsport.nav.Mesh` |
| `steeringHost`, `avoid.wasm` | `bloodsport.nav.avoid` |

## Checks

```sh
examples/nav-web/run.sh        # all functions in Chromium
examples/nav-web/portable.sh   # the same recipes in a native program and Chromium
examples/nav-web/steering.sh   # the same crowd in a native program and Chromium
examples/nav-web/viewer.sh     # the Crossings page
```

They need Blood 0.0.25, wasm-ld, Python Playwright and Chromium.
