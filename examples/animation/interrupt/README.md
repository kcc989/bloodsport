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

## Optional motion limits and fallback

![Live Fox comparison with constrained phase selection](limits.png)

Choose **Compare motion limits**. The right side measures projected motion
for both feet. The left side uses the ordinary phase score. The Fox capture
uses the same license and attribution as above.

`phase_motion` computes point displacement and the magnitude of the
difference between two finite-difference velocity vectors. Supply both
sample intervals in seconds and consistent space and units. Use one
`PhaseMotion` per candidate with `select_limited_phase`. The caller can
combine points or use a different predictor. This application uses the
maximum over the two feet for each metric. The outgoing points come from
the last two pre-IK poses. The incoming points are at simulation ticks 20
and 21 after the proposed start, evaluated at the destination playback rate.

The example normalizes each distance by one Fox unit or 0.01 Knight units.
The limits are 30 normalized units and 400 normalized units per second.
Motion penalties add 0.5 times travel and 0.02 times velocity change.
These choices are illustrative. The bounds constrain candidate features.
They cannot cap actual post-IK travel, especially while releasing a foot.

- An accepted result meets both limits and includes both penalties.
- If the motion limits exclude every otherwise eligible candidate,
  `fallback` is true and the ordinary score selects a phase. This demo
  accepts it and displays **Fallback**. A caller requiring hard limits
  can hold or decline the switch.
- If even the original pose or time constraints exclude every candidate,
  the result is `.None`. The example restarts at zero.

The demo latches offset and rate once per clip change. Selection never
advances the clock itself. The native test also changes modes every tick
for 510 updates, checking cue masks and hip displacement over three full
Walk cycles and rejecting each repeated tick.

### Optional independent humanoid replay

Place the [CC0 KayKit Knight by Kay Lousberg](https://github.com/KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0/blob/672074b73ba276876a19e8816ecdc5241817ab47/addons/kaykit_character_pack_adventures/Characters/gltf/Knight.glb)
at `target/Knight.glb`. Run `examples/animation/interrupt.sh --knight`
and serve the same directory as above. Open `/?human`. The script checks
the local file hash and never downloads it. The original 57-node rig uses
Idle, Walking_A and Running_A. The visual projects its joint origins.
The search receives no contact marker windows for this asset. Targets
alternate every 60 ticks, with 10-tick ramps. The hip delta check uses
the translation on node 49 for the humanoid and node 4 for Fox.

![Live joint projections from the KayKit clips](human.png)

### Observed tradeoffs

Ordinary phase matching → motion limits on the same sequences. Each row
uses that rig's model units. The switch statistic is the 95th percentile
of maximum node travel on the first tick. Errors use full-weight contacts.

| Replay | Accepted / fallback | Unreachable | Mean error | Switch p95 | Peak step | Mean drop |
|---|---:|---:|---:|---:|---:|---:|
| Fox dual | 68 / 0 | 127 → 127 | 2.432 → 2.432 | 1.771 → 1.763 | 2.332 → 2.204 | 0.825 → 0.825 |
| Fox alternating | 69 / 2 | 24 → 42 | 0.038 → 0.068 | 2.370 → 2.247 | 6.254 → 6.254 | 0.758 → 0.906 |
| Knight alternating | 71 / 0 | 8 → 8 | 0.000103 → 0.000108 | 0.01893 → 0.02034 | 0.05378 → 0.05380 | 0.00644 → 0.00651 |

Idle entries and switches without active targets skip search. The limits
slightly reduced Fox p95 travel but worsened alternating foot tracking.
The humanoid results also show why these weights are opt-in.

| Replay | Native median switch µs | Chromium replay µs/tick |
|---|---:|---:|
| Fox dual | 14.68 → 15.91 | 10.45 → 10.61 |
| Fox alternating | 13.42 → 14.75 | 10.22 → 10.52 |
| Knight alternating | 23.86 → 27.01 | 20.31 → 20.91 |

Chromium 156 matched every native output row in this run. The first
humanoid reopen sequence grew linear memory by 192 KiB before stabilizing.
The runner checks that memory stays constant during each playback and
across repeated warm opens. These CPU timings exclude loading and drawing.

## Bounded IK preview

![Fox Run with the ordinary and projected start times on a descending support](project.png)

Choose **Preview contacts** or open `/?project` after running the example.
Select a drop, keep **All 20 samples** checked, then switch to Run or Walk. The cyan line shows platform
height. The solver constrains the foot joint origins. The mesh may extend
below the line. Reload for a fresh descent. Use `/?human&project` with
the optional Knight build. The Fox screenshot uses the same credits above.

1. Rank the 16 cached feature samples with `shortlist_phases`. A caller
   buffer of four matches bounds the expensive search. Stable ties preserve
   input order. The application uses the ordinary phase costs from above.
2. Sample the destination, run the actual fade and compose its skin in
   scratch. Pass the result to `project_contacts` with the previous
   displayed node origins, including visual root shift. The helper runs
   `plant_feet` and measures maximum post-IK node displacement, full-weight
   reach deficit and root drop. Preview owns no timeline or marker cursor.
3. Skip the later solve for any first step over three normalized units or
   full-weight deficit above 0.001 model units. Otherwise repeat at tick 20
   from the same outgoing history, optionally using caller-supplied support
   frames and contact weights at that tick. Accept the first candidate
   whose tick-20 deficit is at most 0.001. This takes at most eight full solves. With a complete path, each later solve also advances up to 18 intermediate root states.
4. If none qualifies, display **Fallback** and use the ordinary top-ranked
   phase. A bounded search cannot establish that every phase is impossible.
   Empty shortlists restart at zero. The SDK leaves both policies to callers.

### What the projection predicted

On the original 708-tick traces, selected first-step peak travel, root drop
and full-weight deficit matched playback exactly. Holding supports fixed
made the largest tick-20 travel errors 0.005 Fox units and 0.116 Knight
units. Supplying the scheduled frames reduced both to zero on this run.
Only two dual-support and five alternating-support switches per applicable
trace survived to tick 20 with a later prediction. Most rapid switches
interrupted the fade earlier.

The original traces selected the same phases as ordinary matching. The
Fox dual case accepted 68 of 68 searches. Each alternating case accepted
70 of 71, with four first-step rejections and one fallback. The remaining
switches skipped search. Projection added CPU work with no improvement
in those traces. For independent timing, compare native median switch
cost below. The ten Chromium replays include non-switch ticks.

| Ordinary → projected with current supports | Native µs/switch | Chromium µs/tick |
|---|---:|---:|
| Fox dual | 15.02 → 33.27 | 10.30 → 12.85 |
| Fox alternating | 13.78 → 28.72 | 10.28 → 12.62 |
| Knight alternating | 24.04 → 56.01 | 21.04 → 24.99 |

### Announced platform motion

The original endpoint-only test gives both feet a known linear descent over 19 intervals,
starting on the switch after 80 idle ticks. Nine drops from 0 to 16
normalized units in increments of two give 540 foot samples per clip
and policy over the next 30 ticks. The table counts geometric misses
of at least 0.001 model units, including fallbacks.

| Clip | Ordinary misses | Projected misses | Fallbacks / 9 |
|---|---:|---:|---:|
| Fox Walk | 196 | 196 | 4 |
| Fox Run | 112 | 63 | 2 |
| Knight Walking_A | 0 | 0 | 0 |
| Knight Running_A | 98 | 98 | 1 |

Only Fox Run improved. With endpoint-only prediction, on three Fox Walk descents the predicted tick-20
pose passed but actual reach failed. The preview applies the root speed
limit once over the horizon. Playback integrates a different request each
tick. The largest Walk root-drop discrepancy was 1.3135 units and peak
node travel prediction error was 0.2552. Applications requiring feasibility
throughout the interval need a trajectory check including intermediate
support and root states.

The installed runner compares all native and Chromium output rows, including
the descent sweeps, and checks for allocations inside every Blood step.
No measured differences, Blood heap allocations during playback or linear
memory growth inside replay loops were observed in the measured run.

### Integrating intermediate support and root samples

The example now defaults to a full path. Its mode 6 input accepts 20
consecutive rows of 11 floats. Each row contains two support frames
(x, y, z, yaw, weight) and a vertical model-root translation. World and
model axes coincide in this fixture. The application subtracts root Y
from the two frame origins before evaluating in model space. The sweep
splits the relative descent equally between downward platform motion and
upward root motion. For arbitrary orientations transform support frames
into model space before calling the animation API.

Tick 1 and tick 20 use full IK. For ticks 2 through 19 sample the same
destination and fade, compose pre-IK transforms, then call
`animation.stance_drop` with that tick's targets and duration. Feed its
result into `RootDrop.previous` for the next tick. This is sufficient here
because the display-only joint correction never feeds back into animation
history. The shortlist caps the search at four candidates, 80 sampled poses
and eight full IK solves. No intermediate root calculation runs after a
first-step rejection.

When only the current frame or two endpoints are available, positive
estimates display **Uncertain** (diagnostic 2). The demo still permits
that provisional phase. A full-path pass displays **Accepted** (1).
A failed search displays **Fallback** (−1), selecting the ordinary phase.
Zero means search was skipped. The caller can instead refuse an uncertain
or fallback entry.

In the same 36 descent trials, full-path tick-20 travel, root drop and
deficit matched playback within 0.00001 units. All three false positives
on Fox Walk became fallbacks, raising its fallback count from four to
seven. The remaining three clip counts were unchanged. No replayed
fallback phase passed the tested first-step and endpoint criteria. This
checks only the ordinary fallback. It excludes other candidates and omitted
phases. The total missed foot samples across the interval remained unchanged
from the endpoint-only preview. Intermediate reach and pole validity are
not tested. Forecast accuracy also depends on receiving the actual future
supports, rate and uninterrupted clip.

| Nine switches per clip | Native median µs, endpoints → full path | Chromium median µs, endpoints → full path |
|---|---:|---:|
| Fox Walk | 59 → 517 | 65 → 660 |
| Fox Run | 61 → 292 | 100 → 315 |
| Knight Walk | 107 → 336 | 95 → 395 |
| Knight Run | 90 → 308 | 85 → 365 |

These single-switch timings include the host call and exclude preparation
and drawing. Maximum observed full-path call times were 1.05 ms native and
1.36 ms Chromium. The work budget caps the number of evaluations. Wall time varies.
