# Reusing a paused pose during camera movement

![Browser view of 1,000 posed Knights](evidence/dense.png)

The lit adapter can reuse its last pose and directional shadow map. This helps
when exploring a paused scene or moving the camera between animation updates.
The application decides whether the previous draw list remains correct.

## Run

Follow the [morph prerequisites](MORPH.md#run) and run
`examples/rig-view/morph.sh --dense` at a committed revision. The script packs
and installs the SDK, checks and tests Blood, builds native and WASM, and runs
both comparisons. Results land in `target/rig-view/dense-native.txt`,
`dense-web.json` and adjacent RGBA and PNG captures.

To explore the scene locally, run the following from the repository root.

```sh
examples/rig-view/build.sh
python3 examples/rig-view/knight.py --morph
python3 -m http.server 8765 --bind 127.0.0.1 --directory target/rig-view/web
```

Open [the camera demo](http://127.0.0.1:8765/compact.html?dense). Move the
slider, disable reuse to repeat the full work or choose Next pose to rebuild
the scene. The ordinary rig viewer also stops submitting unchanged frames
when paused.

## Contract

* On the browser, issue a successful `target.submit(...)` and then pass the
  first 64 bytes of a Blood `gfx.LitView` as a Uint8Array to `target.redraw`.
  This writes the camera and submits the color pass.
* On native, upload and use `lit_record` (or the combined `lit_encode`), then
  finish and submit the encoder. Call
  `lit_redraw(&pass, queue, encoder, output, &view.camera, 64)` and submit
  each encoder before writing the same slot again. Keep the original device
  and queue alive. A discarded encoder requires a fresh full update.
* Redraw keeps the same instance order, LOD split, material ranges, light,
  shadow map, texture bindings, receiver and translucent strips. It retains
  draw metadata by value and uses the existing buffers. A new color attachment
  must have the original size and format. Rebuild after resize or device loss.
* Recompute the full submission for any change to those inputs, including
  camera-dependent selection, sorting or light projection. In the demo a
  bounded horizontal pan keeps the near grid and shadow caster in the list.
  The remaining rows are far outside both volumes throughout. This is not a
  general visibility cache. If nothing moves, skip submission altogether.

## Measurement

The [CC0 KayKit Knight](CHARACTER.md) uses 3,716 vertices, 4,148 triangles,
41 joints and [two morph channels](MORPH.md). The grid uses 120 phase offsets
with a fixed animation tick. The mixed scene includes half the grid and one
off-camera caster after [compaction](COMPACT.md). The shared material already
takes one instanced draw per pass. A full frame dispatches skinning once and
issues three indexed draws including the floor. A camera redraw issues two
indexed draws. At 1,000 submitted instances it writes 64 bytes instead of
1,976,176 bytes (1,968,000 palette, 8,000 morph, 112 view and 64 floor).

The [raw results](evidence/dense.json) use SwiftShader software Vulkan on
a shared cloud machine with wgpu-native 29 and Chromium, a 384×216 target and
512×512 shadow map. Each row below is the median of three submissions after
one warmup per path. The pair order alternates at camera offsets 0, 0.08,
0.16 and 0.24. Wall time starts before CPU preparation and ends at queue
completion, excluding pixel readback, timestamp mapping and presentation.
Full and reused images match byte for byte on each host. All 48 browser
compositor captures agree with the paired native RGB output within one level.
The camera image changes at each step.

| Total | Submitted | Native full ms | Native redraw ms | Browser full ms | Browser redraw ms |
|---:|---:|---:|---:|---:|---:|
| 50 | 50 | 190.7 | 119.6 | 152.8 | 60.7 |
| 50 | 26 | 115.4 | 60.3 | 73.0 | 58.7 |
| 200 | 200 | 522.9 | 329.1 | 437.8 | 143.8 |
| 200 | 101 | 448.6 | 106.0 | 304.0 | 81.1 |
| 1000 | 1000 | 2485.3 | 741.5 | 4132.8 | 883.3 |
| 1000 | 501 | 1469.2 | 414.2 | 989.4 | 457.8 |

Independent stage medians in milliseconds for the full grid of 1,000

| Host | Path | Prepare | Upload | Encode | Skin | Shadow | Camera |
|---|---|---:|---:|---:|---:|---:|---:|
| Native | Full | 0.612 | 0.494 | 0.024 | 1045.875 | 669.455 | 768.196 |
| Native | Redraw | 0.000 | 0.000 | 0.023 | — | — | 740.889 |
| Browser | Full | 0.600 | 0.500 | 0.300 | 958.019 | 630.391 | 1290.697 |
| Browser | Redraw | 0.100 | 0.000 | 0.100 | — | — | 881.911 |

Preparation, host queue writes and command recording use CPU clocks. Full
native upload includes encoder creation. Native redraw includes its one queue
write in encode and does not separately time encoder creation. Browser encode
includes submission, and short wall-clock intervals can round to zero.
Pass timestamps include all work inside each pass, including rasterization.
The last three columns are omitted from run output if timestamps are unavailable.
A missing pass uses −1 in the data. Separate medians, queue overhead, scheduling
and command execution outside passes mean the columns need not sum to wall time.

The measurements point to repeated skinning and shadow work, with little time
spent preparing or uploading the palette. These short software runs have high
variance. Even camera-only draws of the full grid cost hundreds of milliseconds.
Poses or lighting changing every frame still need full work. Hardware timing,
continuous gameplay performance and physical display latency remain unmeasured.
