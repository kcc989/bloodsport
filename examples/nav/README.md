# Try a route

From the repository root, use Blood 0.0.25 (`scripts/bootstrap.sh` or set
`BLOOD` to an absolute compiler path) and Clang 19.

```sh
examples/nav/run.sh --first
```

The runner checks and tests an isolated workspace, builds
[first.blood.in](first.blood.in) as its only app source and runs it.
The last line is
`Round trip verified. Aim X 2.0, remaining 2.5 m.`

- Build two connected triangles once. Keep the mesh while goals change.
- Plan a corridor. Pass a measured pose to `follow`. Only the first
  `n` positions returned by `Found(n)` are current. `progress` reads that
  slice and suggests a point one metre ahead. The app decides how to move.
- Close the first corridor and plan in reverse on the same mesh. The
  old handle reports `Closed`. The final mesh close also releases any
  corridors left by an early return.

The runner copies the template to `main.blood` and removes the unrelated
export list from [package.blood](package.blood). See the
[navigation contracts](../../packages/nav/README.md) for mesh limits and
topology changes.

## Choose the next check

| Run from the root | What it exercises |
| --- | --- |
| `examples/nav/run.sh` | Full demo, including repeated queries, tile edits, route retention and steering. Timings vary by host. |
| `SDL_VIDEODRIVER=dummy examples/nav/view.sh --check` | SDL2 software viewer, 480 frames and barrier changes. Requires a C++ compiler and SDL2 development files. Use `examples/nav/view.sh` on a desktop to interact. |
| `examples/nav-web/run.sh` | [Navigation for JavaScript pages](../../backends/nav-web/README.md). Requires wasm-ld, Python Playwright and Chromium. |

Use [Soundwalk](../soundwalk/README.md) to hear the same source move
along three navigation paths. For a dynamic capsule under gravity see
[Lockgate's turning example](../lockgate/README.md#turning-between-walls-under-gravity).
Neither physics nor audio is needed for the first route.
