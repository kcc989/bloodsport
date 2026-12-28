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
