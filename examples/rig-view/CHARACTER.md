# Textured character and pass costs

![Running clip in Chromium](evidence/knight.png)

Kay Lousberg released [KayKit Adventurers 1.0 under CC0](https://github.com/KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0/blob/672074b73ba276876a19e8816ecdc5241817ab47/LICENSE.txt).
The [optional importer](knight.py) fetches the pinned Knight GLB and checks
its SHA-256 before parsing. Six identity-transformed parts share one skin
and material. The importer combines their indices and vertex streams into
one primitive, drops unskinned accessories, extracts the embedded atlas
and selects Running_A. Bloodshot and the animation package load the
resulting GLB and sample its 41-joint palette. Playback stretches the
0.8-second loop to two seconds for scrubbing. The original GLB stays under
`target/`. No download runs during default builds or CI.

## Reproduce

Use the [rig-view prerequisites](README.md) and a Python environment with
NumPy 2.3.5 and Pillow 13.0.0. For reduction install meshoptimizer 0.2.30a0
(MIT, optional build dependency). Run from the repository root.

```sh
examples/rig-view/build.sh
python3 examples/rig-view/knight.py
python3 examples/rig-view/knight.py --lod
RIG_KNIGHT=1 RIG_LOW=1 examples/rig-view/native.sh --window
python3 -m http.server 8765 --bind 127.0.0.1 --directory target/rig-view/web
```

Open [full](http://127.0.0.1:8765/?mesh=knight&shadow=512) or
[reduced](http://127.0.0.1:8765/?mesh=knight-low&shadow=512).
The native equivalent of reduced is `RIG_KNIGHT=1 RIG_LOD=1`.
Use the same scrub, orbit, shadow, count and camera controls as the robot.
[Native X11 window with 50 instances](evidence/knight-window.png).

For the complete comparison use `examples/rig-view/character.sh` with
SwiftShader for both backends. This rebuilds, imports both variants, tests
the browser through page input, compares CPU and compute captures and
writes `target/rig-view/character.json`. The optional X11 proof uses
`RIG_KNIGHT=1 RIG_LOW=1` with the Xvfb command in the README.

## Pass and transfer contract

* `gfx.atlas_uv` stores two 15-bit top-left UVs and sets bit 31 of a
  LitVertex color. Keep each triangle either textured or direct RGB.
  Both APIs accept a single tightly packed RGBA8 atlas. The shader clamps
  UVs, uses nearest sampling, ignores alpha and lights the stored color
  directly. This opaque demonstration omits color conversion, mipmaps,
  normal maps, PBR and transparent materials.
* Native `lit_material_open` creates the resident mesh, material and
  shadow target. Keep these in caller-owned `LitSlot` entries. Look up by
  device and revision with `lit_find`. Change the revision when any input,
  format, size or limit changes. Submit before eviction with `lit_evict`.
  `lit_upload` yields the current draw descriptor. Record `lit_deform`,
  then `lit_draw` for light and camera in order before reusing that slot.
  `lit_encode` combines these calls into one encoder.
* Browser `litCache(device, capacity)` retains index and bind buffers and
  the atlas under an application revision. Use a new key when data changes.
  Each `litTarget` owns its own dynamic buffers, pipelines and depth targets.
  Close all targets using a key before eviction. The browser check reopens
  the target with zero initial transfer allowance and rejects live eviction.
* Initial and per-frame transfer limits apply before writes. These cap
  upload bytes per operation, excluding reserved GPU memory. This demo uses
  6 MiB at load and 9 MiB per frame to cover all fixtures including CPU
  skinning. Native capture checks its 2,073,600-byte allowance before
  copying one RGBA8 frame. The browser and window renderer request zero
  readback. Test screenshots are external to the draw loop.

## Measurement

Native SwiftShader, 960×540 with 512² shadows. Each p95 in milliseconds
uses 20 poses after five warmups. `native.sh --stages` forces completion
after each upload, compute dispatch, light pass and camera pass. These
wall times include command submission and polling. Camera includes raster,
overdraw, depth, lighting, floor and shadow filtering together. The
experiment neither counts overdraw fragments nor predicts normal pipelined
frame latency. No hardware GPU was available.

| Mesh | Count | Blood | Upload | Skin | Light | Camera |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| full | 1 | 0.007 | 0.4213 | 4.4477 | 4.6496 | 54.1782 |
| full | 10 | 0.0139 | 0.2437 | 19.9658 | 10.8592 | 65.3911 |
| full | 50 | 0.0606 | 0.223 | 39.3443 | 63.9907 | 179.9726 |
| reduced | 1 | 0.2343 | 0.639 | 2.4086 | 5.6 | 82.1578 |
| reduced | 10 | 0.1061 | 2.9202 | 7.4204 | 27.1836 | 120.686 |
| reduced | 50 | 0.4864 | 0.9315 | 29.7516 | 121.7034 | 291.3682 |

At 50 characters, the full batch uploads 4,422,472 bytes once and 98,576
bytes per pose. Camera rendering was the largest stage. The reduced batch
lowered skinning time, but both raster passes took longer in this run.
These sequential software runs show substantial scheduling noise even in
Blood preparation, which does the same palette work for either topology.

The six-part mesh shrinks from 3,716 vertices and 4,148 triangles to 2,150
vertices and 2,071 triangles. In the illustrated pose 4,083 of 518,400
pixels changed by more than 16 in at least one RGB channel, with peak
change 242. Treat the reduced option as a visual tradeoff.

The [full measurements](evidence/character.json) include changes across all
12 native frames. Meshoptimizer targets half the triangles independently
per part with 0.03 relative position error. It retains the selected vertices'
UVs, influences and weights. Position error in the bind pose gives no
guarantee about animated silhouettes, atlas seams or moving shadows.
Compare the [reduced pose](evidence/knight-low.png) with the full view above.
