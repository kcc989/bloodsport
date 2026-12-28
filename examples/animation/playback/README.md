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
the rig-view example with [live.blood.in](live.blood.in). Its setup reuses
`rig_morph` for immutable bind rows, frame offsets and indices. That helper
also bakes a time table which this example immediately frees. Setup parses
the GLB again for a retained clip. Neither setup cost enters the timings.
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
* For GPU deformation, submit 41 × 48 bytes of affine rows and two f32
  weights per instance. The installed shader morphs position, normal and
  tangent before skinning. For CPU deformation, enable `frames:true` with
  zero joints, omit morph storage and set LitView focus.w to 2. Supply
  active LitVertex rows, any receivers, then a pair of float4s per active
  vertex (normal and padding, tangent and sign). The renderer writes the
  pairs to the tail of the reusable capacity buffer. An undersized stream
  is rejected. Both paths use the same indexed draw and fragment shader.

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
| 1 | GPU | 2,088 | 0.040 | 0.008 | 0.85 | 8.95 | 11.65 / 20.92 |
| 1 | CPU | 178,480 | 0.360 | 0.045 | — | 8.81 | 12.97 / 15.12 |
| 10 | GPU | 19,872 | 0.135 | 0.015 | 7.31 | 26.40 | 38.23 / 52.79 |
| 10 | CPU | 1,783,792 | 3.180 | 0.433 | — | 28.34 | 37.84 / 54.39 |
| 50 | GPU | 98,912 | 0.553 | 0.030 | 36.32 | 82.54 | 120.77 / 136.62 |
| 50 | CPU | 8,918,512 | 15.470 | 1.528 | — | 70.32 | 92.43 / 97.84 |

Palette playback cut uploads roughly 90× at 50 instances. CPU deformation
finished sooner at that count on this software adapter. Measure on target
hardware before selecting a path.

| Native CPU medians in ms | 1 | 10 | 50 |
| --- | ---: | ---: | ---: |
| Full surface output | 0.247 | 2.485 | 12.349 |
| Independent palettes | 0.015 | 0.076 | 0.350 |
| One shared pose plus placement | 0.015 | 0.016 | 0.023 |

Native timings cover only Blood sampling and output. The optional
[native compute check](compute.py) uses the installed WGSL entry point.
At the last measured instant, native and browser compute agreed with
the CPU reference within 7.16e-7 across all instance counts. Packed UVs
and tangent signs matched exactly. The test also checks WASM CPU output,
byte-exact CPU uploads at partial and full capacity, bad slot indices,
nonfinite time, truncated input, stale keys and switching to shared poses.
