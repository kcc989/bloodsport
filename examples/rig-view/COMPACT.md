# Visible instance submission

See [continuous pose bounds](DYNAMIC.md) for blended animation, moving cameras, mixed geometry detail and adaptive selection.

![50 visible characters in a 1,000-instance scene](evidence/compact.png)

Each instance uses the [CC0 KayKit mesh](CHARACTER.md) with 3,716 vertices,
4,148 triangles, 41 joints and [two signed morph weights](MORPH.md). A full
1,000-instance draw skins 3,716,000 vertices before clipping. Both hosts use
the same Blood selection code and the existing lit compute and draw passes.

## Reproduce

Follow the [morph prerequisites](MORPH.md#run). From a committed checkout,
`examples/rig-view/morph.sh --compact` installs the standalone SDK, builds
native and WASM, downloads the pinned character if necessary and runs both
hosts. See `target/rig-view/compact-native.txt` and `compact-web.json`.
For an interactive page or to run each step separately from the repository use

```sh
examples/rig-view/build.sh
python3 examples/rig-view/knight.py --morph
RIG_MORPH=1 examples/rig-view/native.sh --compact
python3 examples/rig-view/check_compact.py
python3 -m http.server 8765 --bind 127.0.0.1 --directory target/rig-view/web
```

Open [Visible instances](http://127.0.0.1:8765/compact.html). Pick a scene,
toggle compaction and advance the pose. The count includes retained casters.
Rendering the full list can block the software GPU for several seconds.

## Applying the API

[visibility.blood](../../packages/gfx/visibility.blood) leaves ownership of
the instance list and output memory with the application. Use
`gfx.lit_visible(view,sphere)` for a single decision. For a stable list call

```blood
if gfx.compact_visible(view,bounds,mut ids) is .Some(count) {
    view.instances=count
    for slot in 0..count.to_u64() {
        let source=ids[slot]
        // Pack this source's palette and weights into slot.
    }
}
```

Provide one output index per input sphere. Insufficient space returns None
before writing. Unknown bounds stay in the list. A camera with orthonormal
axes uses the existing six-plane sphere test. With shadows enabled the
selector also retains spheres intersecting the circumsphere of the rotated
light cube from lit.wgsl. This overestimates the shadow volume near its
corners and can retain extra work. A separate shadow pass or custom projection
requires its own visibility policy.

The [application](compact.blood) computes one sphere per discrete pose at
load time. It calls the existing Bloodshot-backed skin sampler and CPU
morph-before-skin reference, then `gfx.enclose_xyz` on the final positions
with 0.001 model units of rounding allowance. The same phase selects the
sphere, weights and palette. The sample applies translation and positive
uniform scale. Continuous blending, extra displacement or different weights
require new bounds. With a general affine transform use a conservative upper
bound on the linear part's largest singular value to scale the radius.
Never assume endpoint bounds cover interpolated joint rotations.

## Validation and cost

Both hosts check every GPU-deformed vertex against its world-space sphere
in the full warmup draws, including rejected instances. The 1,000-source
permutation covers all 120 baked phases. The 59,456,000-byte maximum
vertex readback runs outside timing. At the reference pose the full and
compacted draws matched byte for byte on each host. Chromium compositor
captures agreed with wgpu-native within one RGB level. The 200-source
scene includes a suspended caster outside the camera. Removing it with a
camera-only test changed 70 pixels by over four red levels on each host.

![Retained shadow](evidence/compact-shadow.png)
![Camera-only rejection loses the detached shadow](evidence/compact-camera.png)

[Raw samples](evidence/compact.json) use a 384×216 target, 512² shadow,
one untimed validation pair and five timed pairs with alternating order
and changing poses. Times include Blood preparation, upload, encoding and
blocking queue completion or the browser completion callback. They exclude
readback, presentation and the one-time pose bake. Values are medians in
milliseconds on a shared Linux cloud CPU using SwiftShader. Sample size and
scheduling noise limit comparisons, especially in the fully visible case.

| Sources | On camera | Submitted | Upload bytes, full → compact | Native ms, full → compact | Chromium ms, full → compact |
|---:|---:|---:|---:|---:|---:|
| 50 | 50 | 50 | 98,976 → 98,976 | 144.0 → 175.3 | 167.6 → 171.3 |
| 50 | 0 | 0 | 98,976 → 176 | 105.3 → 3.1 | 292.9 → 19.4 |
| 200 | 20 | 21 | 395,376 → 41,672 | 602.7 → 99.7 | 587.2 → 76.8 |
| 1,000 | 50 | 51 | 1,976,176 → 100,952 | 2,441.1 → 133.4 | 3,313.1 → 326.6 |

Every nonempty submission uses one skin dispatch and three indexed draws
including the floor. At 1,000 sources, workgroups fall from 58,063 to 2,962.
The empty case submits just the receiver draw. The browser test intercepts
the actual dispatch and draw calls. Filtering before palette construction
avoids transferring 1,976 bytes per rejected instance. The fixed packet and
floor cost 176 bytes. Both paths allocate the full capacity once. This
approach suits CPU-owned transforms and avoids sending all palettes to
the GPU for a second selection pass. Hardware timings remain unmeasured.
