# Live palette and CPU surface playback

![Fifty independently phased instances, each with two morph targets](playback.png)

## Run

This optional Linux example uses Blood 0.0.25, Python 3 with NumPy, Pillow
and Playwright, and Chromium at `/usr/bin/chromium`. Supply the
[CC0 Knight.glb by Kay Lousberg](https://github.com/KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0/blob/672074b73ba276876a19e8816ecdc5241817ab47/addons/kaykit_character_pack_adventures/Characters/gltf/Knight.glb)
as `target/Knight.glb`. The runner requires this local input. The
[fixture generator](../../rig-view/knight.py) checks its SHA-256 and
combines the skinned parts, extracts the atlas and adds two animated
shape keys to Running_A. See [license and provenance](../../rig-view/CHARACTER.md)
and [derived tangents, signed coefficients and reflection](../../rig-view/FRAMES.md).

```sh
examples/animation/playback.sh           # compare CPU, WASM and browser compute
examples/animation/playback.sh --native  # include native Vulkan compute readback
examples/animation/playback.sh --serve   # http://127.0.0.1:8031/
```

For native compute use Python wgpu 0.31.1. The recorded run used
`WGPU_BACKEND_TYPE=Vulkan` and
`VK_ICD_FILENAMES=/usr/lib/chromium/vk_swiftshader_icd.json`.
The tests request WebGPU timestamp queries. The interactive page only
requires the storage limits in [litTarget](../../../backends/gfx-web/lit.js).
Pause and seek through the 0.8 second loop, change count or share a pose.
The app caps in-flight work at one submission and coalesces changes.

## API and ownership

The [runner](../playback.sh) installs and audits the committed animation,
assets and gfx package closure with hosts. The external consumer extends
the rig-view example with [live.blood.in](live.blood.in). The live path parses
the GLB once into an owned clip. `live_inputs` copies immutable bind rows,
frame offsets and indices directly from that clip. The same packers serve
the baked rig-view example. Only the comparative native test still calls
the original baking entry point. The browser loads assets in parallel,
releases upload scratch when the target has copied the arrays, and frees
the retained key, sampling buffers, target and device on exit or rejection.
No cooked record layouts change.

* `animation.sample_morph_palettes` takes matching skin and morph data,
  caller-selected seconds, world scratch, a flat palette bank and weights.
  Reserve nodes, times × joints and times × targets respectively. Each row
  contains the skeletal and morph samples at the same instant.
* The app maps each instance to a row and composes its independent world
  placement after sampling. Reuse one row for synchronized instances or
  supply a different time per slot. The app chooses looping and sharing.
  `live_sample` checks for zero Blood heap allocations. Release the opaque
  clip key with `live_close`. No flags or clip clocks are global.
* In this app, `live_sample` mode 0 computes an independent surface map per
  vertex. Mode 1 uses `animation.morph_surface_runs` with
  `animation.skin_runs` prepared once from the same immutable influences.
  Rebuild the runs if the vertex order or weights change. The API checks
  contiguous bounds and trusts the caller to pair the correct mesh.
* Live mode 2 also caches one set of palette and weight rows in the clip
  handle. The key is the complete ordered vector of up to 50 f32 times.
  Repeated samples return 2 for an exact hit, 1 for fresh evaluation and 0
  for failure. Slot mapping and placement are applied anew on every hit.
  Other modes invalidate the cache. Continuous playback never rounds time
  to a previously sampled pose. The cache holds 2,050 transforms, 100 weights
  and 50 timestamps. Releasing the handle drops the cache and run list.
* For GPU deformation, submit 41 × 48 bytes of affine rows and two f32
  weights per instance. The installed shader morphs position, normal and
  tangent before skinning. For CPU deformation, enable `frames:true` with
  zero joints, omit morph storage and set LitView focus.w to 2. Supply
  active LitVertex rows, any receivers, then a pair of float4s per active
  vertex (normal and padding, tangent and sign). The renderer writes the
  pairs to the tail of the reusable capacity buffer. An undersized stream
  is rejected. Both paths use the same indexed draw and fragment shader.

## Startup and sustained playback

The native test alternates the original bake-plus-open sequence and the
single-load path, discards one pair and times ten pairs. The new path
also avoids 237,120 bytes of temporary pose and curve buffers. Bind rows,
indices and shape deltas match byte for byte. A second comparison alternates
scalar and grouped evaluation at exactly the same 65 timestamps per count,
checks the complete output bytes and discards the first five timings.
The 3,716 vertices form 1,380 consecutive influence runs.

Native setup fell from 2.94 ms to 1.16 ms median. Full scalar versus
grouped surface output took 0.282 / 0.228 ms for one instance, 2.660 /
2.231 ms for ten and 13.078 / 10.888 ms for fifty. All sequence bytes
matched. The 50-instance screenshot also matched the prior capture exactly.

A fresh local Chromium page took 737 ms from module startup through its
first completed ten-rig submission. Concurrent device, module and asset
loading took 331 ms, GLB parsing and packing took 23 ms, renderer creation
and staging cleanup took 224 ms and first submission took 158 ms. For
120 additional changing timestamps after five warmups, ten-rig queue
completion took 56.58 / 62.17 / 63.54 ms at p50 / p95 / p99. No time was
reused in this run. WASM linear capacity held at 3,538,944 bytes before
allocating CPU comparison scratch. Browser heap and driver memory are
outside that measurement. This run precedes the paired tests below and
does not interleave CPU draws or timestamp readbacks.

## Measured software costs

Both devices were SwiftShader. Each instance has 3,716 vertices, 4,148
triangles and 41 joints. The [browser test](live.js) alternates which
path goes first, warms five frames and records twenty at 800 × 480,
without shadows. Each row shows median milliseconds except the last
column. Sampling includes FFI, placement and palette packing on both
paths, plus deformation and vertex packing for CPU. Upload is time inside
host writeBuffer calls. Compute and render use pass timestamp queries.
Total spans sampling through queue completion, including submission and
waiting. It excludes presentation, reference readback and query resolution.
These independent medians need not sum.

| Rigs | Deformation | Bytes/frame | Sampling | Upload | Compute | Render | Total p50 / p95 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | GPU | 2,088 | 0.040 | 0.005 | 0.82 | 9.09 | 11.80 / 22.11 |
| 1 | CPU | 178,480 | 0.285 | 0.050 | — | 8.82 | 12.65 / 18.70 |
| 10 | GPU | 19,872 | 0.140 | 0.010 | 7.34 | 26.24 | 35.65 / 50.38 |
| 10 | CPU | 1,783,792 | 2.618 | 0.432 | — | 26.53 | 33.42 / 42.34 |
| 50 | GPU | 98,912 | 0.512 | 0.035 | 36.62 | 83.28 | 121.53 / 138.62 |
| 50 | CPU | 8,918,512 | 13.190 | 1.468 | — | 72.34 | 92.67 / 108.80 |

Palette playback cut uploads roughly 90× at 50 instances. CPU deformation
finished sooner at that count on this software adapter. Measure on target
hardware before selecting a path.

| Native CPU medians in ms | 1 | 10 | 50 |
| --- | ---: | ---: | ---: |
| Full surface output | 0.220 | 2.189 | 11.117 |
| Independent palettes | 0.021 | 0.086 | 0.373 |
| One shared pose plus placement | 0.021 | 0.023 | 0.030 |

Native timings cover only Blood sampling and output. The optional
[native compute check](compute.py) uses the installed WGSL entry point.
At the last measured instant, native and browser compute agreed with
the CPU reference within 7.16e-7 across all instance counts. Packed UVs
and tangent signs matched exactly. The test also checks WASM CPU output,
byte-exact CPU uploads at partial and full capacity, bad slot indices,
nonfinite time, truncated input, stale keys and switching to shared poses.
