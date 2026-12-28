# Three-link load fixture

Run `examples/physics/verify.sh --web` from the repository root, then
`CHROMIUM=/usr/bin/chromium python3 examples/physics/browser_test.py`.
For native only, omit `--web` and the browser command. To repeat the
native study after the build, run
`python3 examples/physics/articulated.py backends/physics-rapier/target/sandbox/drop.so`.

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
18 N·m and limits ±0.55 rad. These are Rapier acceleration-based drives.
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
| 1 | 30 | 4 | 48.30 | 0.2580 | 93.58 |
| 1 | 30 | 12 | 18.65 | 0.0501 | 95.82 |
| 1 | 60 | 4 | 39.26 | 0.0948 | 94.66 |
| 1 | 60 | 12 | 11.10 | 0.0195 | 96.87 |
| 1 | 120 | 4 | 17.57 | 0.0293 | 96.36 |
| 1 | 120 | 12 | 4.42 | 0.0098 | 97.36 |
| 8 | 30 | 4 | 106.02 | 0.1373 | 141.86 |
| 8 | 30 | 12 | 15.62 | 0.0464 | 152.20 |
| 8 | 60 | 4 | 28.02 | 0.0636 | 149.72 |
| 8 | 60 | 12 | 10.10 | 0.0212 | 151.77 |
| 8 | 120 | 4 | 15.52 | 0.0325 | 151.27 |
| 8 | 120 | 12 | 7.54 | 0.0102 | 151.84 |

Twelve iterations reduced both peak errors for every matched pair.
The root motor saturated in each run. At 60 Hz with four iterations
the 8 kg case peaked at 16.92 N·s in the stop contact cache. See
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
hinge angle, which Rapier derives with `asin`. It checks all other fields
for exact numeric equality.
