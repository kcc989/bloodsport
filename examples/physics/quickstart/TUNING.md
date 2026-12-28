# Impulse and recovery

How quickly does a capsule recover speed after a push? How much of a
rigid body's response comes from its inertia? [This Blood loop](tune.blood.in)
runs both experiments in three seconds. Change one setting while paused
to compare it with the grey reference at the same tick rate.
[Save and replay a pair](PRESETS.md) to compare trajectories and recovery
times in Chromium and on Linux.

![Chromium at 1.15 s with increased air acceleration. The capsule leads its reference.](evidence/tuning.png)

## Run the comparison

Use the [quickstart prerequisites](README.md#run-it). From the repository
root, `examples/physics/quickstart/run.sh --tune` runs the Linux measurements.
For the interactive Chromium view and native comparison, run the following
and open <http://127.0.0.1:7314/tune.html>.

```sh
CHROMIUM=/usr/bin/chromium examples/physics/quickstart/run.sh --web --tune
python3 -m http.server 7314 --bind 127.0.0.1 --directory target/physics-workshop/web
```

The [browser controls](tune.mjs) replay a fresh world for each change.
Drag the timeline to pause at a sample. The panels show the current tick,
while the four measurements summarize the entire run. Each grid column is
one metre. The two objects occupy separate lanes and never collide.

## Try one change at 60 Hz

The capsule aims for 3 m/s along X. At 0.5 s the app applies a 4 N·s
leftward pulse to both objects. It also gives the 2 kg virtual capsule
8 N·s upward. The caller chooses acceleration using the previous tick's
support, supplies gravity, permits 5 cm of ground snap and tries
`advance_rest` on the selected floor. At 2 s it requests zero speed.

| Change from default | Observed effect |
| --- | --- |
| Air acceleration from 1 to 5 m/s² | Time to regain 2.75 m/s fell from 0.850 to 0.383 s, before landing. |
| Ground acceleration from 12 to 6 m/s² | Final X fell from 4.920 to 4.490 m. |
| Braking from 6 to 12 m/s² | Travel after the stop request fell from 0.689 to 0.332 m. |
| Slope from 10° uphill to level | Walkable support returned after 0.800 s instead of 0.750 s. |
| Left impulse from 4 to 6 N·s | Final X fell to 3.972 m and sphere spin rose from 4 to 6 rad/s. |
| Sphere mass from 2 to 4 kg | Sphere travel changed from −5 to −2.5 m at the same spin. |
| Sphere inertia from 0.25 to 1 kg·m² | Spin fell to 1 rad/s at the same −5 m travel. |

The dynamic sphere coasts in zero gravity. Its 1 kg, 0.5 m radius
collider contributes 0.1 kg·m². The app adds centered mass and isotropic
inertia to reach the selected totals, then reads them back. These are
authored values independent of the visual radius. For impulse magnitude
J applied 0.25 m above center, expect X velocity −J/m and spin 0.25 J/I.
The orange spoke follows the simulated quaternion.

## Check the rate dependence

The default run produced these results. Times count from the impulse
through the first completed tick reporting walkable support or achieved
X velocity ≥ 2.75 m/s. Braking travel is signed X displacement from
2 to 3 s. Support includes the allowed snap correction.

| Hz | Support (s) | Speed recovery (s) | Braking (m) | Final X (m) |
| ---: | ---: | ---: | ---: | ---: |
| 30 | 0.733 | 0.833 | 0.653 | 4.888 |
| 60 | 0.750 | 0.850 | 0.689 | 4.920 |
| 120 | 0.750 | 0.850 | 0.707 | 4.943 |

Velocity changes before each displacement. Shorter ticks reduce the
distance lost on the first braking tick. Support detection is sampled too.
Keep a fixed simulation rate when comparing settings.

[The driver](tune.py) repeats eight profiles per rate in fresh worlds,
checks the sphere against the impulse equations and compares 12 values
per tick. All 60,480 numerical values matched exactly on the tested Linux
and Chromium builds. This covers those profiles and builds only. The
native tuning driver prints measurements and Chromium renders the lab.
