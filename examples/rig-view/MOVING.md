# Sharing local poses in a moving crowd

![KayKit characters in different phases of the same clip](evidence/moving.png)

The lit adapter already computes skinned vertices once per actor and reuses
them in the light and camera passes. The [dense scene](DENSE.md) also has
only one character draw per pass. In this example, 1,000 actors play the
same clip at 120 exact phases. Grouping actors by phase lets one dispatch
skin 445,920 vertices instead of 3,716,000 per frame. Every frame still
renders all 1,000 actors into both views.

## Try it

Use the [morph prerequisites](MORPH.md#run) and run
`examples/rig-view/morph.sh --moving` from a committed checkout. It installs
the SDK, builds native and WASM, then runs the native and Chromium checks.
See `target/rig-view/moving-native.txt`, `moving-web.json`, the RGBA captures
and browser screenshots. For the UI, run the [local server steps](DENSE.md#run)
and open [the moving grid](http://127.0.0.1:8765/compact.html?moving).
Try 200 or 1,000 actors. Advance the clip with Next pose and toggle sharing
to compare the same frame. The 50-actor case has no duplicate poses.

## Caller contract

1. Use the flat lit GPU skin path, optionally with position morphs. Set
   `gfx.LitView.focus[3]` to −1 and `instances` to the **local pose count**.
   Keep the mesh stride, joint count and shadow settings unchanged. Supply
   each local palette and morph vector once. Use identical pose IDs only
   for equal deformation inputs, including scale, joint transforms, mesh
   and weights. Equal clip names alone do not establish equality.
2. Prefix the ordinary receiver stream with one 16-byte `gfx.Placement`
   per actor in draw order. Each contains three finite world translation
   floats and a zero-based u32 pose index. Only translation varies within
   a group. See `rig_moving` in [compact.blood](compact.blood) for exact
   phase grouping after visibility selection. This demo never quantizes
   poses or interpolates missing frames.
3. Reserve at least `poses + ceil(actors / stride)` capacity. The placement
   rows occupy unused vertex storage after the local poses. For 1,000
   actors and 120 poses this needs 121 slots. The comparison reserves
   1,001 for the unshared control. Account for 16 extra upload bytes per
   actor. Empty lists use the ordinary zero-instance path. Out-of-range
   pose IDs, nonfinite translations and insufficient storage are rejected.
4. Submit through the existing `LitPass.upload` and `LitPass.record` on native
   or `target.submit` on web. Vertex readback returns local poses. Both
   passes apply the placements before projection. The same queue ordering,
   [redraw rules](DENSE.md#contract), resize and close requirements apply.
   This adds no GPU allocation or cross-frame pose cache. Use the ordinary
   path for smooth lighting, frame morphs, material ranges
   or translucent strips. Their ordering and addressing remain unchanged.
   [Camera LOD](PIXELS.md) supports an index split across placements.

## Comparison

The [CC0 KayKit Knight](CHARACTER.md) has 3,716 vertices, 4,148 triangles,
41 joints and two signed morph channels. The camera is fixed. All actors
advance 11 clip ticks between samples, with phase offsets of 17 ticks per
source index. Each path uploads the view, placements with floor, weights and
palettes in four writes. The browser probe checks dispatch size and all
three indexed draw counts (casters, characters, floor). There is one compute
dispatch and the same number of triangles with or without sharing.

| Actors | Local poses before → after | Upload bytes before → after |
|---:|---:|---:|
| 50 | 50 → 50 | 99,776 → 99,776 |
| 200 | 200 → 120 | 398,576 → 240,496 |
| 1,000 | 1,000 → 120 | 1,992,176 → 253,296 |

The exact control uses a separate local palette for every actor, applying
translation in the same vertex shader. The extra native control uses the
original world-space palettes. There the weighted sum includes translation
before rounding, so the test allows at most 0.1% of pixels to differ by
more than one RGB level. The original path saves the 16 bytes per actor
and avoids the placement lookup.

The 24 browser compositor captures match the corresponding native RGB
values within one level. Shared and separate local poses match byte for
byte on both hosts, with a different image at each step. At most
2 of 82,944 pixels exceeded one level in the native world comparison.

[Raw results](evidence/moving.json) use SwiftShader software Vulkan on
a shared cloud machine, wgpu-native 29 and Chromium. See the
[dense timing method](DENSE.md#measurement) for clock boundaries and
resolution. Medians below exclude one warmup and cover three measured
frames per path at 384×216 with 512×512 shadows. The local pair alternates
order and the native world control runs third. All times are milliseconds.

| Host | Actors | Path | CPU prep | Host upload | Encode | Skin | Shadow | Camera | Wall |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| Native | 50 | World | 0.036 | 0.024 | 0.019 | 88.8 | 84.1 | 120.7 | 270.4 |
| Native | 50 | Separate | 0.130 | 0.047 | 0.098 | 46.8 | 80.9 | 134.8 | 262.2 |
| Native | 50 | Shared | 0.035 | 0.024 | 0.021 | 54.3 | 85.4 | 87.6 | 234.0 |
| Native | 200 | World | 0.104 | 0.082 | 0.028 | 220.3 | 329.1 | 588.6 | 1207.2 |
| Native | 200 | Separate | 0.101 | 0.047 | 0.020 | 225.2 | 286.9 | 474.6 | 1038.3 |
| Native | 200 | Shared | 0.763 | 0.060 | 0.120 | 163.3 | 251.6 | 489.4 | 893.6 |
| Native | 1000 | World | 3.506 | 1.132 | 0.271 | 1157.2 | 940.4 | 1569.1 | 4237.9 |
| Native | 1000 | Separate | 3.211 | 1.683 | 0.397 | 1060.1 | 870.0 | 1662.4 | 3753.1 |
| Native | 1000 | Shared | 1.786 | 0.323 | 0.447 | 126.2 | 809.8 | 2037.9 | 2985.3 |
| Browser | 50 | Separate | 0.200 | 0.000 | 0.500 | 63.4 | 77.4 | 152.9 | 344.1 |
| Browser | 50 | Shared | 0.300 | 0.100 | 0.300 | 59.1 | 75.9 | 125.4 | 310.6 |
| Browser | 200 | Separate | 0.200 | 0.200 | 0.400 | 325.6 | 202.5 | 311.9 | 806.9 |
| Browser | 200 | Shared | 0.100 | 0.100 | 0.300 | 169.1 | 197.5 | 293.7 | 712.9 |
| Browser | 1000 | Separate | 0.600 | 0.700 | 0.700 | 880.8 | 585.4 | 868.0 | 2339.2 |
| Browser | 1000 | Shared | 0.600 | 0.200 | 0.800 | 85.8 | 584.2 | 1405.7 | 2100.2 |

The reduction in skin work is most pronounced at 1,000 actors, where the
shared case submits 6,968 compute workgroups versus 58,063. Camera time
increased in both 1,000-actor runs. Both vertex passes still process every
actor, and the shader reads an extra placement per character vertex.
The 50-actor control has identical work counts and illustrates scheduling
noise. These short shared-machine runs include contention from other tests,
especially during the smaller native scenes. They cannot predict hardware
performance or a break-even actor count. Prefer the original layout when
most poses differ. No hardware GPU or physical display was measured.
