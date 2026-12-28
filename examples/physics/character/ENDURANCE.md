# Moving contacts and CCD

Run `examples/physics/character/verify.sh --web` from the repository root.
The script builds the [Blood consumer](endurance.blood) and runs
[the same checks](endurance.py) on Linux and Chromium. For native
only, omit `--web`. To inspect the native results again run
`python3 backends/physics-rapier/target/locomotion/endurance.py`.

Each target repeats 34 traces of 2,048 ticks in fresh worlds and compares
all 12 f32 fields per tick byte for byte within the target. The browser
runner also reports cross-target differences. The physical assertions
apply independently on each target. The runs below used the pinned
Rapier backend. Cross-platform determinism is not an API guarantee.

Each tick records center, linear velocity and translational energy per
unit mass (½|v|² in J/kg) after stepping. This excludes rotation, gravity
potential, energy supplied by moving surfaces and any later commands.
Contact data comes from the final solver manifold. Transitions can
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
