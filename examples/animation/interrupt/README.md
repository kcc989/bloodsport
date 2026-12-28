# Restart a fade from the displayed pose

![A cut and a velocity-carry fade during Run to Walk](comparison.png)

`animation.transition` selects two IDs and a linear weight. `pose_graph`
evaluates the current sources with no history. For an interruptible transition,
feed the graph result or a fresh `sample_locals` result into `fade_locals`.

1. At a switch, snapshot the two most recent **displayed** local poses and
   their actual time separation. Keep those snapshots fixed until the next
   switch. Coalesce multiple requests at one timestamp before sampling.
2. Advance the destination clock. Supply the new target and a separate output.
   Elapsed time is relative to the switch. At zero the result is the current
   snapshot, except a zero-duration transition cuts immediately. At or after
   duration the result is the destination exactly. Then skip the helper.
3. Keep tracking the last two displayed poses, including during a transition.
   On interruption repeat step 1. A frozen fade accepts an empty previous slice.

```blood
let fade = animation.PoseFade { elapsed:seconds, duration:0.25,
    carry:0.045, history_dt:sample_interval }
animation.fade_locals(previous,anchor,target,fade,mut displayed)?
animation.pose_skin(rig,displayed,mut world,mut palette)?
```

The optional positive carry horizon h advances the outgoing pose by
t/(1+t/h) seconds using a backward difference. Rotation uses an aligned
quaternion chord and normalization. Bloodshot's shortest-arc slerp and V3
interpolation blend toward the live target with a cubic smoothstep.
Velocity matching is approximate. Use zero carry after seeks, discontinuous
keys or unreliable history. Overshoot, scale singularities and shortest-arc
branch changes near 180 degrees are possible. Use matching TRS node layouts.
The helper owns no buffers, clocks, events, constraints or movement policy.

## Reproduce

Place the [pinned Fox GLB](../../assets/README.md) in
`target/assets/Fox.glb`. With Blood 0.0.25, Python 3, NumPy, Playwright and
/usr/bin/chromium available, run from the repository root.

```sh
examples/animation/interrupt.sh
python3 -m http.server --bind 127.0.0.1 --directory target/interrupt 8080
```

Open localhost port 8080 and switch clips during a fade. The runner audits an
independent SDK install, builds native and WASM libraries and exercises the
WebGL2 comparison in headless Chromium. The fixed 120 Hz app restarts the
destination on each change. Each tick can request caller-defined cue IDs
(bit 0) and/or node 4 parent-local hip translation (bit 1). The example
reports these without applying movement. The trace checks independent GLB
key interpolation, exact loop and restart cues, disabled outputs, stale
handles, invalid ticks and exact convergence. No Blood heap allocations are
allowed inside a tick. The script also saves a fresh comparison.png.

## One Linux cloud run

708 ticks across Survey, Walk and Run include 108 clip changes with a burst
of 96 single-tick requests. Each switch measures the largest displacement
among 26 world node origins over the first tick and the largest change in
finite-difference velocity across that boundary. Foot error compares world
nodes 21 and 25 with the destination on every tick, without ground contact
labels. All distances use the asset's own units.

| Mode | Peak first step | Peak velocity change / s | Peak foot error | Native µs p50 / p95 | Chromium WASM µs |
|---|---:|---:|---:|---:|---:|
| Cut | 57.27 | 7842.93 | 0 | 4.64 / 6.74 | 4.82 |
| Frozen 250 ms fade | 0.23 | 380.48 | 58.78 | 5.89 / 8.56 | 5.75 |
| Same with 45 ms carry | 2.58 | 76.87 | 58.07 | 6.40 / 8.88 | 6.31 |

Carrying momentum reduced velocity changes while increasing first-step
travel versus freezing. Both fades can lag significantly or fail to catch
up during constant interruption. Neither locks feet. Native timings cover
individual ctypes calls. Chromium 156 reports the upper median per-tick
average of ten full replays. Both include sampling, history, timeline and
palette composition, excluding mesh deformation and drawing. All measured
outputs matched across hosts including 1,728 deformed vertices at tick 132.
The browser used software rendering.

[Fox](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/Fox)
by PixelMannen (2014, CC0), rig and animation by tomkranis (2014), glTF
conversion by AsoboStudio and scurest (2017), both
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The screenshot shows modified playback with a custom transition.

## Optional contact pass

![Same interrupted Fox fade with and without hind-foot targets](contacts.png)

Choose **Compare planted feet** after launching the example. Switch clips
while holding the feet, release them or deliberately move one support too far.
The page reports the applied visual drop, distance to each requested point
and distance outside the two-link reach interval. These are explicit test
targets on two translated, yawing supports. No authored contact annotations,
physics queries or automatic contact detection are assumed.

Use `animation.plant_feet` on a copy of the current fade result after
`pose_skin`. Keep the uncorrected history for subsequent fades. Each
`FootTarget` specifies three consecutive node IDs, a support transform into
model space, a support-local point, an unshifted model-space bend pole and
a weight. Limb branches must be independent. The solver reuses `plant`
and Bloodshot's two-bone IK. It preserves tip orientation at full weight.
For sole alignment or offset sockets use `plant_surface` separately.
The application decides when to acquire, hold and fade each constraint.
Here the release lasts 12 ticks and fades local rotations. Pass zero weights
until any residual drop decays.

The maximum weighted outer-reach request drives `limited_drop`. Feed the
returned value back as `RootDrop.previous` and apply it once along negative
model up when presenting the mesh and sockets. The example caps drop at five
model units and speed at 60 units/s. This only adjusts visual placement.
It may move unconstrained feet through the ground. Distinct legs can request
incompatible heights. A degenerate pole or coincident goal can fail the
solve, in which case discard scratch and retain the original pose.

The same 708-tick replay adds staggered contact windows and moves the right
support up to 50 units away. Foot error measures distance to the requested
support point, unlike the earlier comparison with the destination clip.
Relative speed uses consecutive samples of the same foot in the same group.

| Full-weight samples | Peak error before / after | Peak relative speed before / after |
|---|---:|---:|
| 460 within 0.001 of reach or closer | 36.647 / 0.000011 | 467.14 / 0.00162 |
| 146 beyond reach | 59.316 / 35.312 | 469.46 / 173.12 |

Maximum observed drop reached five. The largest single-tick displacement
among all node origins was 2.8133 on switches and 2.8688 during release.
The replay verifies the geometric deficit against actual residuals at full
weight, exact native repeats, unchanged destination timing and exact pose
recovery after release. Chromium matched all recorded native rows and the
tick-132 mesh exactly in this run. Native median / p95 rose from 6.74 / 9.83
to 8.41 / 13.14 µs and Chromium replay averages from 6.33 to 9.75 µs using
the timing method above, including inactive windows. The second screenshot
uses the same Fox credits and license as the first.

## Optional destination phase search

![Fox Run entered at zero and at tick 130 of 139](phase.png)

Choose **Compare phase selection**. Both sides use the same 250 ms carry
fade, moving supports and bounded IK. Walk advances at half speed, Run and
Survey at full speed. Only the right side chooses a different starting
timestamp. The screenshot uses the same Fox credits and license above.

`animation.select_phase` accepts an explicit list of candidate times and
nonnegative pose costs. Pair each support channel's caller-authored enter
and leave markers in a `SupportWindow`. Entry is inclusive, exit exclusive,
and reversed windows wrap. A matching channel counts once per goal even
with overlapping windows. Missing windows match no goals. For each candidate
within the maximum circular time shift and pose cost, minimize the sum of

- pose cost times `pose_weight`
- circular distance from the preferred time in seconds times `time_weight`
- sum of unmatched goal weights times `support_weight`

The first tied candidate wins. Empty or entirely rejected lists return
`.None`. The application chooses the fallback, number of candidates and
when to search. Work scales with samples × goals × windows. The function
does no sampling, allocation or clock updates itself.

The Fox asset has **no authored contact labels**. For this example we
inspected hind-foot origins below three model units and supplied approximate
windows in ticks at 120 Hz. Walk uses [62,9) and [82,50) for nodes 21 and 25.
Run uses [132,22) and [9,40). Low height alone does not establish contact.
Survey, inactive supports and rejected searches use zero. At load, the
consumer stores six joint positions for each of 16 evenly spaced candidate
starts per locomotion clip, evaluated 20 simulation ticks after entry.
Rebuild those features if the rate or prediction horizon changes. The
displayed mesh always uses the current sampled clip and fade.

At each switch, score the projected pose against current support points,
holding their frames fixed for prediction. Each leg contributes its contact
weight times (foot distance + four times outer overreach) plus 0.2 times
distance to the previous pre-IK foot. Time and missing-support weights are
both 12, pose weight is one, maximum shift is 0.55 seconds and the pose cost
limit is 500. Start the destination clock immediately at the selected offset.
Skipped intervals emit no events. The test checks marker crossings and
parent-local hip deltas against independently interpolated GLB keys.

### Tradeoffs in the 708-tick replay

Each cell compares restarting at zero with selecting a phase. Both
schedules use the same 108 switches. The first repeats the two-support
challenge above at the new rates. The second alternates hind feet every
60 ticks with ten-tick ramps and removes the impossible platform excursion.

| Metric | Two supports | Alternating |
|---|---:|---:|
| Nonzero starts | 0 → 36 | 0 → 70 |
| Unreachable full-weight samples | 127 → 127 of 606 | 32 → 24 of 489 |
| Mean foot error before IK | 15.280 → 15.047 | 12.417 → 14.179 |
| Mean foot error after IK | 2.432 → 2.432 | 0.115 → 0.038 |
| Peak support-relative speed | 114.06 → 114.06 | 39.61 → 55.07 |
| Mean visual root drop | 0.887 → 0.825 | 0.723 → 0.758 |
| Peak first-tick node travel | 2.561 → 2.332 | 4.796 → 6.254 |
| Native median switch µs | 10.41 → 13.07 | 10.30 → 12.15 |
| Chromium mean tick µs, upper median replay | 8.82 → 9.53 | 9.00 → 9.63 |

The alternating example traded greater peak travel and speed for lower
average solved error. The two-support example could not resolve an
impossible platform offset. Phase search cannot guarantee reachable poses
or smoothness. The drop cap remained five throughout. All four native traces
matched exact repeats and Chromium on this run, including the sampled mesh.
Timing excludes preparation and drawing.
