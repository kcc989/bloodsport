# Stride on a rotating support

[Compare landing and release](RELEASE.md) on the same physical trace with a fifth pose mode.

[Install Stride](README.md#run) into a new directory. The installer runs
both experiments, writes the measurements and PNGs, then audits the SDK
against the source archive. From the generated directory, run the commands below.

```sh
# Rebuild after editing app/turn.blood or app/main.blood
python3 rebuild.py
python3 turn.py
python3 -m http.server 8080 --bind 127.0.0.1 --directory web
```

Open [the rotating deck](http://127.0.0.1:8080/turn.html). Choose **Turn**,
then toggle **Hold sole orientation on the deck**. The green robot's foot
pivots about the same point. Select **Edge** to inspect one missing ray,
**Jump** for flight or **Overreach** for a target outside the chain's
reach. The slider, play and pause controls operate on the recorded poses.

![Half turn at tick 126. Orange shows the original pose and green shows the planted foot.](turn.png)

## Collision and pose

Only the root sphere and the 12 × 0.76 m kinematic deck collide. At 60 Hz
the caller sets the deck angular velocity and drives the root along an
authored path. The deck reverses from +0.85 rad/s to −0.65 rad/s at tick
96. The application reads the *actual* post-step rotation from the world.

Two filtered vertical rays exclude the sphere and sensors. Each starts
0.30 m above the nominal floor level relative to the root and travels
0.34 m. In this symmetric bend the uncorrected tip projects directly below
its hip. Each hit must belong to the deck and have an upward normal. A hit
allows the corresponding stance window to acquire a point in deck space.
A miss fades its constraint over 50 ms. A ray can find nearby support
before the sphere collides. The feet have no rigid bodies, friction,
independent collision response or ability to drive the root.

The caller supplies two disjoint leg chains to `animation.plant_feet`.
The orientation option stores the sole rotation relative to the deck on
acquisition and blends it back with the same weight as the point target.
It only changes the foot transforms used for skinning. The original box
robot has 160 vertices and seven palette entries. Knee cuffs blend upper
and lower leg weights. `animation.skin_positions` deforms the geometry
on CPU. Native Pillow and Chromium Canvas 2D independently project the
resulting faces in depth order. Intersecting faces can sort incorrectly.
These captures exercise skinned geometry without a GPU performance claim.

## Local application ABI

`stride_orbit` fills 2,880 floats. The first 1,440 use the original motion
layout. The second half contains six values per tick, in this order, support
quaternion Y and W, left hit flag and height, right hit flag and height.
This representation is specific to pure yaw about the origin. Use
`stride_turn` with this input, a separate 9,600-float pose output, the mode
and a separate 115,200-float XYZ output (240 × 160 × 3). Modes 0–2 are FK,
deck point IK and fixed-world point IK. Mode 4 applies the [limited target policy](RELEASE.md). Mode 3 holds deck-relative
sole yaw. The functions return 240 on success and zero on failure. The
original `stride_motion` and `stride_pose` interfaces are unchanged.

## What the measurements mean

* Tip drift compares the projected ankle point to the moving anchor at
  full weight. Corner drift follows each of the four bottom vertices of
  each sole from the first full-weight tick of a continuous stance, in
  deck coordinates. Consecutive full-weight samples give step slip.
* Penetration measures maximum depth of a bottom corner within the deck
  footprint, including release. It can miss intersections between sampled
  points. Maximum tip step measures 3D displacement in world coordinates
  over any one tick, including swing, root travel and transitions.
* The test checks each application buffer limit, compares replay and
  native/browser records, rejects stale world closure, and compares two
  sets of five rendered masks. It frees the WASM scratch
  allocation in a finally block and checks both linear memory sizes after
  warmup. These checks do not measure live heap bytes or prove leak freedom.

## Recorded limits

Measurements that name Chromium 156 or an older commit are from the previous
solver, Rapier. The current solver, bbox3d, gives slightly different numbers.

[Linux x86-64 and Chromium 156](turn-reference.json) at
`020f2c968360e066eb05cc68bfb11fdc106ef98c` matched all 502,080 output
floats. The colored robot masks overlapped by at least 96.2% in all five
capture pairs. Only the right ray hit on the first 34 ticks despite the
root staying grounded. Both missed for 25 ticks during the jump.

| Interval | Full-weight samples | Point IK with free yaw, corner drift mm | Locked corner drift mm | Max tip step mm | Max penetration mm |
| --- | ---: | ---: | ---: | ---: | ---: |
| Edge | 30 | <0.001 | <0.001 | 137.8 | 8.5 |
| Reversal | 51 | <0.001 | <0.001 | 119.6 | 5.7 |
| Turn | 50 | 236.6 | <0.001 | 139.1 | 9.4 |
| Jump | 23 | 200.9 | <0.001 | 70.6 | 2.6 |
| Overreach | 51 | 390.9 | 390.9 | 484.3 | 40.6 |

The jump interval includes a stance acquired during the preceding turn.
Locking sole orientation leaves the point solution unchanged. In the turn,
tip drift stayed below 0.001 mm even while a corner moved 236.6 mm with
free yaw. On the long stride, 28 of 51 full-weight targets exceeded reach
and peak consecutive planted slip reached 44.3 mm. The large release step
remains visible. A production gait needs a policy for releasing or moving
the target earlier.

Each replay runs one physics trace and four skinned pose traces, including
host copies. The seventh ordered batch mean of 12 after warmup measured
23.65 µs per simulated tick on native and 60.00 µs in Chromium. Neither
WASM memory grew during these repeats. Display and capture are excluded.
