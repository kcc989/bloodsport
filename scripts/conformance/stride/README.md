# Stride · Articulated feet on a moving support

Use this external lab to measure horizontal foot drift with a translating
floor. The [rotating-deck test](TURN.md) adds per-foot probes and a skinned robot. The application owns the gait, support decisions, transform history
and fixed 60 Hz clock. The installed project uses just `physics`,
`animation` and its `bloodshot` dependency. `physics` brings `bbox3d`. There is no host code.

## Run

Use Linux x86-64 with a C linker, Python 3.12, Chromium
and the [pinned Blood setup](../../../docs/VALIDATION.md#reproduce-the-manual-suite).
The lab needs no native graphics driver, SDL, npm or asset download.

```sh
scripts/bootstrap.sh
export PATH="$PWD/.tools/blood:$PATH"
python3 -m venv .tools/stride-venv
source .tools/stride-venv/bin/activate
python3 -m pip install Pillow==13.0.0 playwright==1.62.0
export CHROMIUM=/usr/bin/chromium
scripts/conformance/stride/install.sh ../my-stride
cd ../my-stride
python3 -m http.server 8080 --bind 127.0.0.1 --directory web
```

Open [Stride](http://127.0.0.1:8080/) and select Overreach. Follow the skinned robot link to inspect the rotating case. At tick 232
the target ring moves away from the straight leg. Select Jump to see the
rings disappear during flight. The slider moves through the pose records.
The two panels show the same motion with forward kinematics (FK) and with
inverse kinematics (IK) anchored to the moving deck. The readout includes
a third solve deliberately pinned to a fixed world point.

Stop the server with Ctrl+C. The installer already built and tested both
targets. Inspect `report.json`, `turn.json`, the PNGs, `trace.h` and `audit.json`.
Change the movement, contact window or drop limit in `app/main.blood`.
From the new directory run `python3 rebuild.py && python3 check.py && python3 turn.py` to
verify changes independently of the checkout. Update the expected motion
in the test if you change the experiment. The app ABI is version 1.0.
Call `stride_motion` with 1,440 writable floats. Pass those six floats per
tick to `stride_pose` with a separate 9,600-float output and mode 0 (FK),
1 (deck) or 2 (world). Both return 240 ticks on success or zero on failure.

## Measurement

The dynamic sphere represents the root's support proxy. The active contact
pair with a kinematic box gates the authored stance windows. The real
deck position at acquisition defines the moving anchor. It stays fixed
in deck coordinates until release. On each tick the app reconstructs a
fresh pose and uses the public `animation.contact_fade`, `pose_skin` and
`plant_feet` functions. Two disjoint 0.48 + 0.48 m chains bend toward
a rotating pole. The visual root can drop by at most 50 mm at 0.6 m/s.
This correction never drives the solver body. No hidden world or character
controller participates.

Each tick contains two rows of 20 floats. Offsets 0, 3, 6 and 9 hold
world XYZ for hip, knee, tip and moving anchor. Offsets 12–19 hold weight,
unreachable distance, visual drop, solve residual, deck X, active pair,
root X and root Z. FK has zero solver residual by convention. The test
recomputes geometric errors independently from the actual joint positions.

* Root path sums horizontal distances in deck coordinates over the 47
  internal steps of each interval. The reversal alternates direction
  every eight ticks. The turn rotates the hips 180° over 47 intervals.
* Drift is horizontal tip-to-anchor distance at full weight. Step slip
  subtracts deck displacement from the same tip's horizontal displacement
  across two consecutive full-weight ticks. Unreachable samples remain in
  the totals. Penetration includes partial-weight and released feet too.
* Native shared-library output drives Pillow. The WASM module drives
  Canvas 2D in Chromium. These are projected skeleton diagnostics. The test
  compares colored bone masks by intersection over union and independently
  compares all numeric records. It does not time a GPU or evaluate a mesh.
* Each CPU stage gets one warmup and 25 timed 240-tick calls, divided by
  240. Reported p95 is the 24th ordered batch mean. It includes host call
  overhead and amortized setup. Browser timestamps have limited resolution.
  No rendering or screenshot time enters the measurements.

## Translating fixture scope

A point on each leg is constrained. The fixture does not model heel and
toe roll, separate foot collision shapes, moving stairs, rotating supports,
collision avoidance between legs or a production gait. The root proxy's
contact is shared by both stance windows. Smooth release and limited reach
can still cause visible penetration. The exaggerated final interval keeps
its anchor past reach to expose this limit. A real application can shorten
its stance window, change the next step or accept slip explicitly.

## Measured limits

Measurements that name Chromium 156 or an older commit are from the previous
solver, Rapier. The current solver, bbox3d, gives slightly different numbers.

![Tick 232. On the right, the anchored chain reaches full extension and still misses the ring.](overreach.png)

The [recorded run](reference.json) used Linux x86-64 and Chromium
156.0.8078.79 at revision `8ce9a81d89abe23e96806d63051166e5b6f1473e`.
The native and browser poses matched across all 28,800 scalar values.
The five pairs of bone masks overlapped by 94.3% or more. The included
capture shows tick 232 with FK in orange and deck-relative IK in green.

| Interval | Root path on deck, m | Fully weighted foot samples | FK peak drift, mm | Fixed-world IK, mm | Deck IK, mm | Deck IK peak step slip, mm |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Travel | 0.546 | 49 | 233.3 | 199.8 | <0.001 | <0.001 |
| Rapid reversal | 0.920 | 51 | 137.0 | 200.0 | <0.001 | <0.001 |
| Half turn | 0.351 | 50 | 256.7 | 150.0 | <0.001 | <0.001 |
| Jump and landing | 0.468 | 21 | 267.4 | 150.0 | <0.001 | <0.001 |
| Overreach | 2.722 | 51 | 1158.2 | 424.4 | 384.4 | 44.0 |

No foot had full weight during flight (ticks 150–176). In the long stride,
28 of 51 fully weighted goals exceeded reach despite the 50 mm drop cap.
Peak 3D shortfall was 477 mm. Across all phases the deepest tip penetration
was 41.1 mm in that interval and 10.1 mm in the jump interval. A small
fully planted drift alone does not establish convincing transitions.

One repeat after the full suite completed measured these wall times per
simulated tick. Each sample is a batch mean as described above. The short
browser calls are sensitive to timer precision and scheduling.

| Stage | Linux median / p95, µs | Chromium WASM median / p95, µs |
| --- | ---: | ---: |
| World, steering and contact trace | 5.17 / 6.87 | 11.25 / 30.83 |
| Pose with FK alone | 0.30 / 0.39 | 0.42 / 0.83 |
| Pose with FK and deck IK | 1.16 / 1.89 | 2.50 / 6.25 |
| Pose with FK and fixed-world IK | 1.24 / 2.07 | 3.75 / 17.08 |
