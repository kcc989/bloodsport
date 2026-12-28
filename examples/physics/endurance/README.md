# Mixed contact endurance

Run from the repository root with the physics toolchain, Python 3, Playwright and Chromium. Omit both `--web` flags for Linux alone. This is an opt-in profile outside routine CI.

```sh
examples/physics/endurance/build.sh --web
CHROMIUM=/usr/bin/chromium python3 examples/physics/endurance/measure.py --web
```

Use `--ticks 2400` to double the default duration. Accepts multiples of 16 from 64 to 4096. The build stages a standalone Blood consumer. The browser version adds a clock import, served on loopback with cross-origin isolation.

## Reproduction contract

[The rig](rig.blood) drives 24 position-kinematic platforms through three fixed sensor strips. Each supports nine shared-shape boxes of 1–1.8 kg constrained to vertical translation. Another 24 dynamic capsules swing on limited motorized hinges attached to a fixed rail. The caller issues one target per platform and one motor batch per tick, alternating 1, 2, 1 and 4 substeps at 120 Hz. This gives 20 simulated seconds over 1,200 ticks.

[The runner](run.blood) advances a second world independently, then replaces that world halfway through with a checkpoint restored from the primary. It rebinds handles by creation order and keeps the application clock. Every tick must reproduce all body pose and velocity bits, ordered graph keys, point counts, sensor flags, cached impulse bits and ordered event keys, flags and substeps on the same host. This tests observable continuation. The history belongs to the primary world and stays there across the comparison.

The full 64-frame ring allows 512 edges and 512 events per frame and fails on truncation. Every 16 ticks the runner checks 24 platform contacts for unexplained transitions. An eight-frame ring separately caps both lists at 16 and skips ticks with zero-based index 12 modulo 37. It checks the loss counts against the full recording. Skipped events can only be counted from the reference. A gap is visible on the next capture.

[The harness](measure.py) saves timing-free rows under `backends/physics-rapier/target/endurance/{native,browser}.bin`. Each little-endian `<6I2fIfI` row stores summed active track frames (zero between scans), edge count, sensor count, event count, packed losses (8 bits skipped then 12 each for omitted edges and events), cumulative evictions, first stack top center height, first hinge angle, substeps, peak neighbor penetration and overlapping neighbor count. Cross-host checks require identical integers and absolute differences below 1e-5 for each sample in meters or radians. They do not compare every body across hosts.

## Example results

Linux x86-64 and headless Chromium 156, one 1,200-tick run. Times in µs show median / p95. The primary step includes the public API call. Timings exclude target input, the second world, sparse capture and validation.

| Operation | Linux | Chromium |
| --- | ---: | ---: |
| Step 1 | 1285 / 1650 | 1315 / 1505 |
| Step 2 | 2573 / 3236 | 2605 / 2965 |
| Step 4 | 5127 / 6096 | 5208 / 5690 |
| Full capture | 24 / 51 | 35 / 55 |
| 24 tracks over 64 frames | 96 / 569 | 223 / 360 |

Stepping dominated. In a separate before/after run before adding depth and loss telemetry, binary search over sorted graph prefixes reduced median time for the 24 tracks from 181 to 94 µs native and 313 to 258 µs in Chromium. Each host reproduced its original telemetry bytes. Chronological event scans and result allocation remain included. Timing varies with host load.

The graph held 287–306 edges including 72–90 sensor pairs. Full capture saw 1,746 events. The sparse ring omitted 331,623 edges and 284 events from captured frames, plus 37 events across 33 skipped ticks. Of 216 aligned neighboring pairs, 82–216 had positive vertical overlap at tick end. Peak sampled penetration was 2.04 mm. This measures adjacent center spacing against combined half heights at sample times only. Maximum cross-host hinge angle difference was 2.98e-8 rad. Height and penetration samples agreed exactly.

Native Python process RSS sampled every 50 ms rose from 16.2 MiB to a sampled peak of 20.9 MiB and ended at 20.5 MiB. Browser Blood / solver linear memory capacities grew from 1.125 / 1.125 MiB to 2.25 / 4.44 MiB. Both measurements include validation worlds and buffers. Short peaks can escape RSS sampling and allocated WASM pages do not measure live objects.

A second 2,400-tick run on both hosts reproduced the same peak sampled depth and maximum cross-host angle error. The full timeline saw 3,186 events. The sparse timeline missed 284 through clipping and another 80 on 65 skipped ticks. Native sampled peak RSS was 21.1 MiB.
