# Three-link load fixture

Run `examples/physics/verify.sh --web` from the repository root, then
`CHROMIUM=/usr/bin/chromium python3 examples/physics/browser_test.py`.
For native only, omit `--web` and the browser command. To repeat the
native study after the build, run
`python3 examples/physics/articulated.py target/physics/sandbox/drop.so`.

[The Blood application](articulated.blood) depends on physics alone. It
drives a three-link pendulum for eight seconds under 9.81 m/s² gravity.
Each box is 0.14 × 0.98 × 0.14 m with hinge anchors 1 m apart. The first
two links each weigh 1 kg. The last weighs 1 or 8 kg and strikes a
fixed stop on one side. The planar mechanism starts hanging at rest.
Sleeping is disabled and each tick uses one outer step.

The root requests alternating −1 and +1 radian targets each second with
stiffness 1200, damping 48, maximum torque 80 N·m and limits ±0.70 rad.
This deliberately drives into the limits. Each lower hinge uses a
zero-target position motor with stiffness 600, damping 32, maximum torque
18 N·m and limits ±0.55 rad. The drives accelerate the bodies, whatever their mass.
The gains provide compliant motion and do not specify a physical spring
constant in N·m/rad.

## Measurements

The host checks all 16 fields per tick. In order they are three relative
angles, three motor rows, three limit rows, the tip hinge linear row norm,
the cached stop normal impulse, maximum planar distance between paired
world anchors, mechanical energy, tip endpoint X and Y and an attached
flag. Energy sums gravitational potential relative to the starting pose,
translational energy and rotational energy using the box inertia about Z.
It excludes actuator energy storage. Motors supply work and impacts
dissipate energy, so constant mechanical energy is not expected.

| Tip kg | Hz | Iterations | Peak anchor error (mm) | Peak excess angle (rad) | Peak energy (J) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 30 | 4 | 8.75 | 0.0356 | 94.22 |
| 1 | 30 | 12 | 6.53 | 0.0077 | 95.79 |
| 1 | 60 | 4 | 5.16 | 0.0132 | 94.78 |
| 1 | 60 | 12 | 5.13 | 0.0056 | 96.74 |
| 1 | 120 | 4 | 5.07 | 0.0061 | 96.27 |
| 1 | 120 | 12 | 5.00 | 0.0065 | 97.23 |
| 8 | 30 | 4 | 13.79 | 0.0381 | 145.83 |
| 8 | 30 | 12 | 6.53 | 0.0162 | 149.96 |
| 8 | 60 | 4 | 7.49 | 0.0247 | 149.20 |
| 8 | 60 | 12 | 5.22 | 0.0075 | 151.11 |
| 8 | 120 | 4 | 4.96 | 0.0126 | 150.84 |
| 8 | 120 | 12 | 5.01 | 0.0072 | 150.84 |

The peaks occur when the tip hits the stop. The sweep then stops the tip
in the middle of the step, and the other links wait for it. Each hinge may
open by 5 mm for this. At 30 Hz the solver adds some error of its own.
The root motor saturated in each run. At 60 Hz with four iterations
the 8 kg case peaked at 17.97 N·s in the stop contact cache. See
[constraint load semantics](../../packages/physics/README.md#reading-constraint-loads)
before comparing cached readings across schedules. Limits are iterative
and this test measures only tick endpoints.

## Caller-owned release

A thirteenth trace repeats the 8 kg, 60 Hz, four-iteration case with a
2 N·s threshold on the norm of the final linear joint rows. The first
crossing was 2.652 N·s at tick 241 (zero-based). The application records
that sample, calls `detach`, checks handle invalidation and records the
disconnected state from tick 242. The tip falls freely. A zero threshold
keeps the chain attached. This is a schedule-specific diagnostic policy.
It cannot detect every transient load between samples and supplies no
material failure model.

[The replay](articulated.py) runs each trace twice per target and checks
7,200 tick records per sweep. Repeats within each build must match byte
for byte. The cross-target comparison permits 1e-7 rad in the reported
hinge angle. It checks all other fields
for exact numeric equality.
