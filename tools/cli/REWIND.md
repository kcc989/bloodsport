# Rewind an independent launch scene

Run a local developer exercise from a trusted SDK checkout. It creates a
physics project outside the SDK, changes the application's launch speed,
runs Blood checks and tests, and builds for Linux and the browser. It also
tests damaged and incompatible saves. Use the [physics setup](README.md#portable-application-starters)
with Blood 0.0.25, LLVM 19, Python 3.10+,
Playwright and Chromium (`CHROMIUM` or /usr/bin/chromium). `rewind` itself
needs Python and Playwright only for `--backend web`. Native rewind uses the
library of the project without a window or GPU.

```sh
cli="$PWD/tools/cli/bloodsport"
work=$(mktemp -d)
python3 tools/cli/debug_rewind.py "$work/Training"
cd "$work/Training"
cat result.json
```

The first eight commands advance 64 simulation ticks, landing the body and
applying a 0.75 scale. The next command presses Space. For each backend the
exercise saves on the floor and again in flight, then restores from disk
in fresh hosts. From the floor save it also tries the same three intervals
without pressing Space. Inspect `native-save/observations.json` for the
complete original trajectory and `native-wait/branch.json` for the alternative
suffix. Compare `body.y` and `body.vy` at equal ticks. The bundled graphics
scale affects the display, while the Blood launch rule controls velocity.

## Save, resume and try a different suffix

Use a generated physics project with a `rewind` registration.
`describe` gives the supported protocol, build types and limits. In the
exercise directory the project is `training` and the build folders are
`native` and `web`. To use a new project, first run `build --project DIR
--target native --output native` or the corresponding web build.

```sh
"$cli" describe --project training
"$cli" rewind --project training --build native --backend native \
  --inputs jump.json --at 8 --output landed
"$cli" rewind --project training --build native --backend native \
  --resume landed --branch wait.json --output alternative
"$cli" rewind --project training --build web --backend web \
  --inputs jump.json --at 9 --output airborne
"$cli" rewind --project training --build web --backend web \
  --resume airborne --output repeated
```

- `--at` is the zero-based index of the **next** input. Supply a nonempty
  prefix and suffix. The input array uses the controlled browser schema,
  limited to 128 commands and 64 KiB. See `schema browser-inputs`. Both
  backends accept the registered launch commands. The browser drives
  actual key and canvas events. The native driver calls the exposed Blood
  scene ABI at 576 × 220.
- Saving writes `solver.bin`, `state.json`, `inputs.json`, the original
  `observations.json` and a digest manifest. The CLI reads these files back
  and validates the suffix in a **new process or Chromium instance** before
  publishing the directory. No earlier simulation inputs run during restore.
- A separate `--resume` verifies the original suffix again. The replayed
  observations must match exactly within that build, including translation,
  linear and angular velocity, rotation, mass, clock, scale and submitted
  geometry measurements. This check covers exposed state. It does not
  establish equality of every internal solver cache or rendered pixel.
- `--branch` supplies only replacement commands after the save. The CLI
  checks the original suffix first, then runs the alternate suffix twice
  from the same saved state. Read `report.json` for the first changed field
  and `replayed.json` for the original suffix. Choose fresh output paths.

## What the application owns

The generated `app/inspection.blood` wraps `physics.World.save_bytes` and
`World.load_bytes`. The scene owns two bodies in creation order. It
validates that layout and looks up the moving body at ordinal 1 again
before closing the previous world. New applications must supply their own
binding rules. The clock, held input and tuning revision belong to the
controlled host. They travel alongside the solver bytes. The app caps a save
at 1 MiB. The browser stages only the generated runtime files on loopback.

**Only open trusted local projects, builds and saves.** The CLI checks
registration, backend, architecture, host driver and runtime file hashes.
The solver also checks its format, target and CRC. These checks detect
mistakes and corruption. They do not authenticate a file's author. Never
load another user's binary or save to reproduce a report. Keep the exact
build directory for later restores. Rebuilds can change its identity.

For a different backend or revision, recreate a scene with the
[physics API](../../packages/physics/README.md) and replay the input log
using [diagnose](DIAGNOSE.md#compare-a-browser-host-with-linux). That
comparison tests selected observations across builds. A saved session
is specific to one build and target. The CLI never falls back to replaying
the prefix when a persisted save is incompatible.
