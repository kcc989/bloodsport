# Try a Detour route

From the repository root on Linux x86-64, use Blood 0.0.25
(`scripts/bootstrap.sh` or set `BLOOD` to an absolute compiler path),
Clang 19, Git, ar and a C++17 compiler. The native build fetches pinned
Recast v1.6.0 once. For an offline build set `RECAST_SOURCE` to an
absolute path to a clean checkout at
`6dc1667f580357e8a2154c28b7867bea7e8ad3a7`.

```sh
examples/nav/run.sh --first
```

The runner checks and tests an isolated workspace, builds
[first.blood.in](first.blood.in) as its only app source and runs it.
Look for `Detour round trip verified. Aim X 2.0, remaining 2.5 m.`

- Build two connected triangles once. Keep the mesh while goals change.
- Plan a corridor. Pass a measured pose to `follow`. Only the first
  `n` positions returned by `Found(n)` are current. `progress` reads that
  slice and suggests a point one metre ahead. The app decides how to move.
- Close the first corridor and plan in reverse on the same mesh. The
  old handle reports `Closed`. The final mesh close also releases any
  corridors left by an early return.

The runner copies the template to `main.blood` and removes the unrelated
export list from [package.blood](package.blood). Keep the dependency's
`allow_ffi` and provide `bloodsport.nav.Detour` in your app. The package
requires a native link step. See the [navigation contracts](../../packages/nav/README.md)
for mesh limits, topology changes and browser differences.

## Choose the next check

| Run from the root | What it exercises |
| --- | --- |
| `examples/nav/run.sh` | Full Linux demo, including repeated queries, tile edits, route retention and steering. Timings vary by host. |
| `SDL_VIDEODRIVER=dummy examples/nav/view.sh --check` | SDL2 software viewer, 480 frames and barrier changes. Requires SDL2 development files. Use `examples/nav/view.sh` on a desktop to interact. |
| `examples/nav-web/run.sh` | [Browser Detour](../../backends/nav-web/README.md) through Blood WASM. Requires wasm-ld, npm, Python Playwright and Chromium. |

Use [Soundwalk](../soundwalk/README.md) to hear the same source move
along three navigation paths. For a dynamic capsule under gravity see
[Lockgate's turning example](../lockgate/README.md#turning-between-walls-under-gravity).
Neither physics nor audio is needed for the first route.
