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

## Solver tuning

After building, run the eight profiles in separate processes for more comparable memory readings.

```sh
CHROMIUM=/usr/bin/chromium examples/physics/endurance/profiles.sh --web
# A single profile
CHROMIUM=/usr/bin/chromium python3 examples/physics/endurance/measure.py --web --ticks 320 --profile arms
```

Each 320-tick run advances the same 268 bodies over 640 outer substeps. The primary world stays live across a checkpoint comparison at tick 160. Every profile compares the two worlds as above. Per-profile dumps named `{native,browser}-PROFILE.bin` append peak hinge anchor separation (f32 meters) and sleeping box count (u32) to each legacy row. The default also writes the original files. Anchor separation uses the measured arm center and orientation to transform the 0.4 m local lever into world space and measures distance to the fixed pivot. These f32 values include roundoff, particularly near x = 46 m. The measurements sample tick ends.

- `two` and `eight` set world iterations. All remaining profiles keep the default four.
- `arms` requests four extra iterations on each driven capsule. `stacks` requests four on just the lowest box of each stack. Rapier takes the maximum request on each active solver island, including connected bodies. See Rapier 0.22.0 under `src/dynamics/island_manager.rs` and `src/dynamics/solver/island_solver.rs`.
- `filtered` sets the three sensors' collision masks to zero. This removes sensor reporting and retains solid interactions. The backend uses Rapier's MultiSAP broad phase. Collision groups are tested in `src/geometry/narrow_phase.rs` after candidate generation. This comparison makes no claim about broad-phase pruning.
- `park` and `awake` hold platform targets between simulated seconds 1 and 4, then resume the paused phase. The motors keep running. Only `awake` disables automatic sleep on the 216 boxes. The harness requires the parked boxes to sleep by tick 240 when enabled and all to wake by tick 320. Compare these two profiles to each other since the motion differs from the other six.

### Observed tuning tradeoffs

One Linux x86-64 / Chromium 156 run. Step times are medians for the 160 single-substep calls in each profile. Memory shows sampled peak process RSS on Linux and combined final linear memory capacities for the two WASM modules. These measurements include the second world, history and harness buffers. Timings vary with host load.

| Profile | Step µs Linux / Chromium | Active edges | Events | Peak overlap mm | Peak anchor error µm | MiB RSS / WASM |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| default | 1238 / 1460 | 287–306 | 676 | 2.039 | 4.47 | 20.8 / 6.56 |
| two | 823 / 845 | 288–306 | 676 | 4.045 | 12.14 | 20.8 / 6.62 |
| eight | 2449 / 2290 | 288–306 | 674 | 2.027 | 3.81 | 20.8 / 6.44 |
| arms | 1352 / 1385 | 287–306 | 676 | 2.039 | 3.81 | 20.8 / 6.56 |
| stacks | 2362 / 2260 | 288–306 | 674 | 2.027 | 4.47 | 20.8 / 6.44 |
| filtered | 1219 / 1418 | 212–216 | 226 | 2.039 | 4.47 | 20.3 / 6.19 |
| park | 1295 / 1395 | 287–306 | 484 | 2.971 | 4.47 | 20.8 / 6.69 |
| awake | 1379 / 1315 | 287–306 | 484 | 2.971 | 4.47 | 20.6 / 6.56 |

Two iterations reduced cost and nearly doubled the peak stack overlap. Raising four to eight globally improved peak overlap by only 0.012 mm here. On each host, the arm-only override reproduced all 320 eight-iteration hinge angle and anchor-error samples while matching the default stack height, overlap and depth samples. The stack override reversed this pattern and cost nearly as much as eight global iterations. The script verifies those sample comparisons for this fixture. Different connectivity may yield different islands.

During ticks 201–240, median single-substep time with sleeping enabled was 124 / 155 µs, versus 1393 / 1295 µs with sleeping disabled. The full-run median includes the approach to sleep and subsequent motion. Filtering removed all sensor pairs and 450 transitions with little observed step-time change. Choose masks based on the evidence the application needs.

All eight profiles reproduced same-host body and contact samples across replay and restore. Across hosts, integer telemetry matched and the largest sampled hinge-angle difference was 2.98e-8 rad. Sampled height, depth and anchor errors agreed exactly.

## Wake latency

```sh
examples/physics/endurance/build.sh --web
CHROMIUM=/usr/bin/chromium python3 examples/physics/endurance/activation.py --web
```

[The activation trial](activation.blood) lets the 268-body rig settle for 320 single steps at 120 Hz without driving the platforms or motors. At rest it replaces the comparison world with a checkpoint copy. The next 64 ticks combine four disturbances in separate groups of six lanes each.

| Caller action | Awake before solving | Awake after one step |
| --- | ---: | ---: |
| Raise six supports 3 mm per step | 0 boxes | 54 boxes |
| Apply +0.9 N·s vertically to each top box | 6 boxes | 54 boxes |
| Grow each bottom box from 1.00 to 1.04 m high | 6 boxes | 54 boxes |
| Start six hinge velocity motors | 6 arms | 6 arms |
| Leave remaining bodies alone | 0 | 0 |

All 168 activated bodies stayed awake for the observation window. The 72 controls stayed asleep. The trial checks state immediately after commands and after the next solver call. The 8.33 ms sampling interval limits timing precision. The counts describe this contact graph. They do not prescribe when an application should wake or sleep a body.

The original box replacement woke the owner but left old contact points in use. On both hosts the platform and the enlarged box overlapped by 21.87 mm while the contact separation still indicated 1.87 mm of penetration after 64 steps. See Rapier 0.22.0 `src/geometry/narrow_phase.rs` (shape workspace reset) and Parry 0.17.6 `src/query/contact_manifolds/contact_manifolds_cuboid_cuboid.rs` (reuse via `try_update_contacts`). The regression compares measured world bounds and contact separation every step on an axis-aligned pair. The default run now measured 18.94 mm after one step and 1.90 mm after 64. This test intentionally allows initial penetration.

### Step costs on wake

One Linux x86-64 / Chromium 156 run, µs per step. Idle is the median over the last 40 resting ticks. First is one observation including the contact refresh. Active is the median over the following 63 ticks. Timings exclude setup, replay, inspection and caller commands.

| Profile | Idle | First | Active |
| --- | ---: | ---: | ---: |
| default | 52 / 90 | 1379 / 1695 | 954 / 1040 |
| two | 51 / 85 | 639 / 1350 | 542 / 625 |
| eight | 52 / 90 | 1785 / 3525 | 1666 / 1795 |
| arms | 52 / 85 | 1150 / 2010 | 942 / 980 |
| stacks | 56 / 85 | 2245 / 3125 | 2097 / 1685 |

The default idle scan of 240 dynamic bodies took 10.19 / 12.50 µs with scalar activation and 3.93 / 6.88 µs with the batch API. The harness times eight scans per tick including counting awake bodies and reuses output storage. There is no mass wake or sleep operation in this workload.

Targeted arm samples matched the eight-iteration hinge angle and default stack samples. The stack override matched the eight-iteration stack measurements, but the unmodified hinge angle differed from default by up to 0.000214 rad over the 64 active ticks on each host. Rapier may combine small components into islands during activation. A body's local setting cannot guarantee isolation. The previous continuously driven fixture did not exhibit this difference.

Within each profile, the observable same-host replay checks above passed. Across hosts, counts agreed and maximum sampled position, angle or separation difference was below 3e-8 in the respective units.
