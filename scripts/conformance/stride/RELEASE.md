# Comparing foot release on the same physical replay

Run the [Stride installer](README.md#run) and open
[the rotating deck](http://127.0.0.1:8080/turn.html). Select **Compare
release policies** to jump to tick 238. The left panel uses the original
joint blend. The right panel limits travel of the visual target before
solving each leg. The camera changes to show the separation from the side.
Use **Quarter speed** or the slider to inspect the transfer. These controls
play recorded samples and do not change the 60 Hz simulation.

![Tick 238. The orange robot has almost returned to its swing pose. The green robot is still moving its raised foot forward.](release.png)

## What changes

The application reuses one 240-tick physics trace. Both modes keep the
same body motion, root collision flags, per-foot rays, anchor positions,
stance weights, release times and visual root drop. The test compares all
eight vertices of each fully weighted shoe against the original, including
unreachable contacts. Neither foot applies force to the world.

In mode 3, `animation.plant_feet` blends joint rotations over three ticks.
That can move the tip far in one step when a goal remains beyond reach.
In mode 4 the caller applies the following policy.

1. Use `animation.stance_drop` with the same visual limits as mode 3.
   Project an unreachable anchor to the leg's reach sphere before blending
   the target toward the uncorrected swing point.
2. When a foot ray hits, use its measured height as a lower bound. During
   partial weight and swing, limit the requested descent to 35 mm per tick.
   Limit 3D target travel to 60 mm plus root displacement, clamped between
   80 and 125 mm. A fixed 95 mm trial left the next reachable stance
   122 mm short at tick 236. The extra budget lets the foot catch up.
3. Recheck floor height, project to reach, and call `animation.plant`
   on the fresh pose. Keep 2 mm of bend reserve below full weight.
   Limit sole yaw by blending across the short quaternion arc when its
   chord exceeds 0.10. Apply skinning after solving.

The limits are policy choices for this rig and timestep. A new support
height or a very fast root can invalidate a step bound. The capture reports
actual motion after solving. The original goal remains the reference for
every error even when the commanded target changes.

## Trace and observations

Measurements that name Chromium 156 or an older commit are from the previous
solver, Rapier. The current solver, bbox3d, gives slightly different numbers.

Run `python3 turn.py` in the external project. The checker compares every
native and browser float byte for byte, then writes `release.csv` with
two rows per tick. The root height is sphere center Y minus its radius.
The ray samples the uncorrected foot's horizontal position. The minimum
sole Y includes overhanging corners. The penetration statistic in
`turn.json` considers corners within the actual deck footprint only.
A point sample can miss intersections along an edge.

* At tick 175 both rays missed. At 176 they hit while the sphere remained
  airborne. At 177 the root contacted the deck. The right-foot stance
  weight progressed from 0 through 0.259 and 0.741 to 1 at tick 178.
  The left foot remained in swing. At 177 its limited sole was 95 mm
  above the deck versus 52 mm originally. Lower step size delays descent.
* At 238 the left foot was releasing with weight 0.259. The root was
  grounded and the ray still hit. The original sole reached 39 mm below
  the deck and the limited sole remained 259 mm above it. A ray hit
  conveys nearby geometry. The shoe has no collision shape.

All distances below are maxima in millimetres. Each cell gives the
original and limited results. Step size is 3D displacement in one tick.
Sole step tracks the same skinned bottom corner over adjacent ticks.
Landing covers ticks 174–182 within the longer jump interval.

| Motion | Tip step | Sole step | Knee step | Penetration |
| --- | ---: | ---: | ---: | ---: |
| Edge | 137.8 → 81.1 | 140.1 → 83.5 | 119.9 → 81.8 | 8.5 → 1.1 |
| Reversal | 119.6 → 82.6 | 122.5 → 85.5 | 88.1 → 68.3 | 5.7 → <0.001 |
| Turn | 139.1 → 80.0 | 198.8 → 105.3 | 114.3 → 77.2 | 9.4 → <0.001 |
| Jump | 70.6 → 68.8 | 148.4 → 96.4 | 112.8 → 90.2 | 2.6 → <0.001 |
| Landing | 56.2 → 37.1 | 56.4 → 37.5 | 46.8 → 38.8 | 2.6 → <0.001 |
| Overreach | 484.3 → 125.0 | 485.2 → 126.0 | 173.6 → 142.1 | 40.6 → <0.001 |

## Acceptance

The [3 cm proposal](../../../docs/SPEC.md#12-acceptance-criteria-and-performance-targets)
remains unmet on the complete experiment. Use one sample per leg and tick
where the original stance weight equals 1. Measure tip displacement from
the requested moving anchor. The limited policy leaves those samples
effectively unchanged. The 177 reachable samples alone give a misleading
picture of total tracking quality.

| Sample set | Count | Horizontal RMS | 3D RMS |
| --- | ---: | ---: | ---: |
| All full-weight goals | 205 | 74.6 mm | 97.5 mm |
| Reachable | 177 | <0.001 mm | <0.001 mm |
| Beyond reach | 28 | 201.9 mm | 263.8 mm |

The largest unreachable error remains 484 mm in 3D. An earlier step,
a different target or a change to the physical trajectory would alter
the experiment. The transition comparison holds those inputs constant.

The [reference record](release-reference.json) comes from a fresh external
installation at `633da33cdb9a1587a7619cc2bc7d938d9062b3d4`, on Linux
x86-64 and Chromium 156. Both hosts matched all 626,880 floats including
the mesh. Eight pairs of software-rendered masks overlapped by at least
96.1%. Both WASM memories stayed at their warm sizes over 12 replays.
Timing includes one physical trace, five pose and skin traces and host
copies per batch. Compilation of other projects overlapped this run.
It is unsuitable for comparing CPU speed with the prior four-mode run.
