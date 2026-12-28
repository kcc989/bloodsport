# Moving contacts and CCD

Run `examples/physics/character/verify.sh --web` from the repository root.
The script builds the [Blood consumer](endurance.blood) and runs
[the same checks](endurance.py) on Linux and Chromium. For native
only, omit `--web`. To inspect the native results again run
`python3 backends/physics-rapier/target/locomotion/endurance.py`.

Each target repeats 46 traces of 2,048 ticks in fresh worlds and compares
all 12 f32 fields per tick byte for byte within the target. The browser
runner also reports cross-target differences. The physical assertions
apply independently on each target. The runs below used the pinned
Rapier backend. Cross-platform determinism is not an API guarantee.

Each tick records center, linear velocity and translational energy per
unit mass (½|v|² in J/kg) after stepping. This excludes rotation, gravity
potential, energy supplied by moving surfaces and any later commands.
For the planar arrival tests, Z position and velocity slots instead carry
the accepted cast fraction and step call count. Contact data comes from the final solver manifold. Transitions can
describe contacts absent from that final sample. All distances are meters.

The fixed schedule uses 1/60 s. The variable schedule repeats 1/120,
1/40, 1/100 and 7/300 s, averaging 1/60. In the crossing test the
sequence advances one extra slot between launches to vary impact timing.
Outer steps divide each tick equally. The internal CCD cap is separate.

## Translating wedge

Two position-controlled walls translate together along X with amplitude
0.4 m at 1 rad/s. Acceleration (−4, 0, −8) m/s² holds a dynamic sphere
of radius 0.25 m against both faces. Each tick uses the measured wall
point velocities and normals. A proposed velocity adds another tick of
that acceleration to the post-step velocity. The control run discards
both proposals. Two separate runs issue the sequential or simultaneous
velocity as a command for the next step. This extra command tests
response under sustained load. It is optional application code.

All runs maintained both contacts. Over fixed and variable schedules
with one and four outer steps, one pass over both planes left up to
0.101 m/s into the first wall. Simultaneous projection left less than
3e-12 m/s inward. The largest post-step geometric overlap was 1.45 mm
or less in either case. Peak energy stayed below 0.083 J/kg. Removing
inward velocity does not correct existing positional error.

## Translating and rotating deck

A dynamic 0.4 m cube starts 1 m off axis on a 6 m square deck. The deck
translates sinusoidally with amplitude 0.35 m and turns at 0.45 rad/s.
Drift measures horizontal distance from a material point carried
rigidly by the deck. The cube is supported by friction alone.

| Initial velocity | Outer steps | Peak drift at 60 Hz | Peak drift with variable ticks |
| --- | ---: | ---: | ---: |
| At rest | 1 | 0.230 | 0.215 |
| At rest | 4 | 0.337 | 0.330 |
| Matched linear and angular | 1 | 0.262 | 0.249 |
| Matched linear and angular | 4 | 0.359 | 0.353 |

The cube stayed in contact for all 34.13 seconds of each run. Matching
initial velocity reduced peak point slip from 0.645 to below 0.18 m/s.
Four outer steps reduced peak manifold penetration from 3.94 to 2.16 mm
but increased drift. A caller requiring rigid attachment should choose a
constraint or an explicit support-relative trajectory.

## Moving wall

Every eight ticks, launch a 0.1 m radius sphere from X = −1 at 200 m/s.
The 0.02 m thick wall translates along X with amplitude 0.2 m at
2 rad/s. Each trace contains 256 launches. The near-face gap is
wall X − sphere X − 0.11. A gap below −0.11 indicates the center crossed
the wall center plane. Below −0.22 the sphere is completely through.
These checks sample tick endpoints only. The gap ceases to be the
minimum separation after the center crosses.

| CCD cap | Outer steps | Center crossings, fixed / variable | Worst near-face gap | Peak post-step J/kg |
| --- | ---: | ---: | ---: | ---: |
| Off | 1 | 256 / 256 | −25.977 | 20000 |
| Off | 4 | 236 / 242 | −25.977 | 20000 |
| 1 | 1 | 0 / 0 | −0.07553 | 20000 |
| 1 | 4 | 0 / 0 | −0.07511 | 0.081 or less |
| 4 | 1 | 0 / 0 | −0.05642 | 20000 |
| 4 | 4 | 0 / 1 | −0.19884 | 1.28 or less |
| 4 | Travel budget | 0 / 0 | −0.02238 | 0.081 or less |

No CCD-enabled launch cleared the far side in the recorded samples.
With one outer step, CCD sometimes limited travel while retaining
launch velocity until the next tick. Increasing both counts to four
still allowed one center crossing. For the final comparison the app
asks `physics.travel_substeps` for a 0.02 m budget using |vx| + 1 m/s
in this one-axis fixture. Launch ticks can require 252 outer steps.
This trades substantial work for smaller overlap. The budget limits
estimated per-step travel and does not bound penetration. These results
do not rule out missed collisions between samples or in other scenes.

## Splitting at a predicted arrival

[The arrival consumer](arrival.blood) compares two schedules on the same
inputs. Both use the default internal CCD cap of one, a wall with 5 m
half-height and the same sphere launch and translation as above. The
accelerated pair adds +20 m/s² on X. The rotating pair adds a sinusoidal
wall tilt around Z with amplitude 0.15 rad at 3 rad/s. The baseline uses
the 2 cm travel budget with speed plus 1 m/s, or plus 3 m/s for rotation.
These allowances are fixture choices.

The alternative makes one cast on each of the 256 known launch ticks.
For translation, `sweep_moving` casts the ball against the moving wall.
For rotation, `cast_hull` sweeps a prepared convex wall in the translating
sphere frame, excluding the original wall. Spin is the change in tilt.
This represents both paths for a sphere translating at constant velocity.
Acceleration during the launch is omitted from the prediction and still
acts during actual stepping. The test independently checks the predicted
sphere-to-plane gap within 0.2 mm for every accepted fraction.

After a converged interior hit the caller steps to arrival, then for
10 µs (2 mm of nominal launch travel), then for the remaining time.
The short step gives the solver an opportunity to resolve velocity
before the long remainder. There are no velocity edits after launch.
For an unusable prediction the caller subdivides the first 6.25 ms
into 256 steps and runs the remainder once. This fallback depends on
the known 0.8–1.2 m starting distance and 200 m/s launch. Follow-up
ticks use one step. Every call gets a new interpolated wall target and
its own event readback. World frame increments check call counts.

### Variable schedule measurements

| Path and schedule | Outer steps | Step calls | Casts accepted / attempted | Peak sampled depth (mm) | Contact ticks | Events | Linux / Chromium (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Translation, budget | 45696 | 2048 | 0 / 0 | 22.38 | 2044 | 511 | 154.5 / 212.8 |
| Translation, split | 2814 | 2559 | 255 / 256 | 2.14 | 1808 | 512 | 12.0 / 30.7 |
| Acceleration, budget | 45696 | 2048 | 0 / 0 | 22.27 | 2048 | 511 | 153.6 / 213.0 |
| Acceleration, split | 2814 | 2559 | 255 / 256 | 2.33 | 2048 | 511 | 12.3 / 18.9 |
| Rotation, budget | 68528 | 2048 | 0 / 0 | 22.02 | 1591 | 520 | 268.2 / 375.4 |
| Rotation, split | 13482 | 2517 | 213 / 256 | 13.80 | 1312 | 525 | 54.0 / 79.0 |

Times are one warmed repeat of a complete 2,048-tick run on the cloud
machine. Native includes the ctypes call and trace copy. Chromium times
the WASM export before transferring the trace to Python. Treat them as
illustrative. Only physical and work-count bounds gate the replay.

The schedules produce **different trajectories**. Peak XY differences
between paired tick endpoints were 0.0219 m for translation, 0.0216 m
for acceleration and 1.1285 m for rotation. Contact presence changed on
236, 0 and 395 ticks respectively. The tilted wall permits substantial
tangential motion. Peak translational energy in the rotating pair was
227.26 versus 227.98 J/kg. The other pairs stayed below 0.081 J/kg.
Neither schedule is a reference solution for physical accuracy.

Depth uses the signed face gap at call endpoints, including the extra
split samples. Contact ticks use the last manifold each tick. Neither
schedule crossed the center plane at the sampled positions. The casts
check specified paths only. Internal substeps and the actual accelerated
or post-impact paths have no continuous clearance proof. Keep scheduling
application-specific, particularly when trajectory or event timing matters.

## Rotating wall audit

Run `ROTATION_AUDIT=1 examples/physics/character/verify.sh --web` to add
seven 2,048-tick traces to the normal replay. [The audit](rotation.py)
checks 256 variable-schedule launches per trace. It adds angular
velocity, wall tilt, wall position and cast outcome to the arrival data.
Each target checks the physics bounds independently and the runner
prints whether the recordings match byte for byte.

### Separating cast failure from CCD clamping

The original split run had 213 converged casts and 43 Failed statuses.
All 43 had a returned hit. None was an empty query or a time at an
endpoint. A temporary Linux build logged failure branches in Parry
0.17.6 `src/query/nonlinear_shape_cast/nonlinear_shape_cast_support_map_support_map.rs`.
Restricting the log to the 256 explicit hull casts excluded internal
CCD queries. In 41 cases the closest points routine returned Intersecting
after the start time. In two, the witness difference was too small to
normalize at the default epsilon. Both branches return Failed. The
instrumented recording matched the original bytes. The shipped backend
uses the unmodified dependency.

The experiment first keeps the launch and cast schedule
unchanged and disables CCD **only after** the short contact step or
fallback, restoring it at each launch. This diagnostic leaves every
initial prediction unchanged.

For launch 233 (zero-based, tick 1864) the fallback ran in both cases.
Y at tick 1871 changed from 1.194 to 2.344 m with CCD disabled after
arrival. The finer reference reached 2.321 m. The original split run
still reported 18.30 m/s along Y. Rapier 0.22.0
`src/dynamics/ccd/ccd_solver.rs::clamp_motions` integrates the next pose
for a shortened interval at predicted impact. Repeated clipping can
reduce travel along the face even when speed stays high. Turning CCD
off risks missed collisions. The other runs keep it enabled.

The bounded run applies `travel_substeps` to the remaining time and
later ticks using current speed plus 3 m/s and 4 cm of travel per step.
This limits the distance a single clamp can discard. The retry run also
calls `retry_hull` with 80% and 70% prefixes. Both linear displacement
and rotation are scaled to trace the same initial path. Of the 43
failures, 33 converged on the first retry and 10 on the second, for
309 total casts. The app retains the dense fallback for unresolved
predictions. No SDK setting or body velocity is changed by the query.

### Independent checks

On launch the sphere travels parallel to X until contact. Let t be
normalized time, h tick length, x and a the starting wall X and angle,
and dx and da their changes. Bisection solves

```text
(x + 1 + t (dx − 200 h)) cos(a + t da) − 0.11 = 0
```

The gap changes sign and decreases throughout this fixture. Normal
closing from translation exceeds 197 m/s and the angular term is below
3 m/s. The independently computed first face crossing and every accepted
cast time agreed within 0.47 µs. This check covers the ideal pre-impact
motion. It does not bound the integrated post-impact path.

For a uniform radius 0.1 m sphere the rotational contribution to
energy per kg is 0.002 ω². A tangential impulse at the contact point
changes tangent velocity by 0.04 times the Z spin change. The audit
compares that relation at launch-tick end using the impact tangent.
Further interactions with the turning wall can also affect the result.
The 95th-percentile residual was 0.0643 m/s for split and 0.0014 m/s
with retries. Corresponding relative point slip was 0.177 and 0.091 m/s.
Peak combined kinetic energy was 319.30 and 319.42 J/kg respectively,
compared with 20,000 J/kg at launch. These are dissipative contacts.

### Cost and reference sensitivity

The two fine runs divide the first 6.25 ms into four or eight calls
with 256 outer steps each and use 24 or 48 steps for the remaining
duration and following ticks. Differences are XY distances at each
eight-tick endpoint versus the finer run. Depth is sampled at call
boundaries. Timings cover a single exported call per trace, excluding
browser transfer. They are illustrative and depend on host load.

| Schedule | Outer steps | Median / p95 difference (m) | Peak depth (mm) | Linux / Chromium (ms) |
| --- | ---: | ---: | ---: | ---: |
| Travel budget | 68528 | 0.057 / 0.299 | 22.02 | 262 / 393 |
| Original split | 13482 | 0.058 / 0.869 | 13.80 | 55 / 82 |
| Diagnostic CCD off after arrival | 13482 | 0.039 / 0.260 | 13.87 | 51 / 71 |
| Bounded after arrival | 26122 | 0.035 / 0.260 | 3.89 | 100 / 147 |
| Bounded with retries | 15242 | 0.034 / 0.257 | 2.57 | 194 / 165 |
| Fine | 311296 | 0.004 / 0.135 | 1.51 | 993 / 1459 |
| Finer comparison | 622592 | — | 0.52 | 2303 / 3996 |

The fine runs differed by up to 0.295 m and their peak energies were
320.17 and 342.85 J/kg. Their p95 slip also rose from 2.77 to 3.11 m/s.
The finer solution is a sensitivity check. Its own convergence is
uncertain, especially in the tail. The strongest evidence here is the
controlled change in CCD scheduling and the independent first-contact
calculation. No run proves continuous clearance.
