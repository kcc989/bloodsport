# A four-second physics loop

Use this sample to tune how quickly a capsule stops, drive a two-link arm
and optionally insert a barrier while the world is running. The application
owns all three decisions. Only `physics` and `character` are required.

[Open the interactive workshop guide](LAB.md) to change braking, steer the
capsule and scrub through the two-link mechanism on Linux or Chromium.
The [impulse and recovery lab](TUNING.md) compares mass, inertia, slope
support and air control at 30, 60 and 120 Hz. [Save two presets](PRESETS.md)
and export their aligned trajectories to CSV.

[![Workshop in Chromium with the capsule stopped at a streamed barrier](evidence/chromium-barrier.png)](LAB.md)

## Run it

From the repository root, with Blood 0.0.25, Clang and LLD 19, Rust 1.90
and Python 3.10+ on PATH, run the native example.

```sh
examples/physics/quickstart/run.sh
```

For Chromium, also install the Rust `wasm32-unknown-unknown` target,
Python Playwright and Chromium. Set `CHROMIUM` for a system browser or
omit it for Playwright's installed Chromium.

```sh
CHROMIUM=/usr/bin/chromium examples/physics/quickstart/run.sh --web
```

[run.sh](run.sh) packs the committed SDK, installs the two packages in a
temporary workspace, builds the locked Rapier adapter and runs the Blood
consumer. To start your own project, copy [the manifest](package.blood.in)
with [the loop](demo.blood.in) and [the tuning export](tune.blood.in)
into an app directory, dropping the `.in`
suffixes. Keep the relative SDK paths and workspace members shown in the
script. [replay.py](replay.py) shows native and browser hosts.

## Follow one tick

1. **Publish scene changes between steps.** In the optional streaming run,
   tick 90 inserts a fixed box at x = 5.5 m. The application keeps the body
   handle and releases its shared shape handle. The installed collider retains
   the geometry. Tick 180 removes the box. For independently delivered tiles,
   see [the region example](../regions/).
2. **Set actuator targets.** The arm has two one-metre links on Z-axis hinges.
   Anchors are local to each body. Both joints have ±0.7 rad limits. The upper
   motor switches from +0.45 to −0.45 rad halfway through. The lower joint
   swings freely within its limits. Read the achieved angle after stepping.
3. **Move the capsule.** Supply a target speed in m/s to `axis_velocity`,
   then pass the result and gravity to `character.advance`. Keep `tick.next`
   for the next update. The capsule is a query against the current world.
   It never pushes the arm in this lane. Use `actual_velocity` for achieved
   speed and `residual` for requested travel left over after collisions.
4. **Step once** with `world.step(1.0/60.0, 1)`. Record the capsule position,
   achieved speed, residual, hinge coordinate and support flag. The caller
   closes each world after 240 ticks.

## Tune the stop

The sample accelerates at 12 m/s² to 3 m/s, requests zero speed for ticks
60–89, then resumes. Change `SCENARIOS` in the host to try other braking
rates, adjusting its expected distances to match. The table uses the first
tick below 0.001 m/s and includes that tick in the stopping time.

| Braking | Stop time | Stop distance | Final x without barrier |
| --- | ---: | ---: | ---: |
| 6 m/s² | 0.500 s | 0.725 m | 10.525 m |
| 12 m/s² | 0.250 s | 0.350 m | 10.150 m |

Velocity changes before displacement each tick, so measured distances differ
slightly from continuous-time braking. With the stronger brake and streaming
enabled, the capsule center stopped near x = 5.140 m at the barrier and
finished at 7.790 m. The final-pose probe classified 233 of 240 ticks as
walkable. Treat that flag as a sample of nearby geometry. It does not measure
time spent in the air.

The upper hinge reached −0.426 to +0.403 rad under load. Linux and Chromium
differed by at most 2.99 × 10⁻⁸ across 3,600 values in one run. The host
accepts absolute differences below 0.0001 for this fixture. It replays the
same commands in fresh worlds. No saved solver state crosses targets.
