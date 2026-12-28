# Installed clip gallery

![Two skeletal blends, a two-target cube and two textured morph primitives at phase 0.5](gallery.png)

## Reproduce

Use Linux, Blood 0.0.25, Python 3 with Pillow 12.1+ and Playwright,
and Chromium at `/usr/bin/chromium`. Copy the four GLBs from the
[rig](../../assets/README.md) and [morph](../morph/README.md) source
links into `target/assets/`. Use the uncompressed MorphPrimitivesTest.
The runner checks the [rig hashes](../../assets/rigs/samples.sha256)
and [morph hashes](../morph/samples.sha256) locally. It downloads nothing.

```sh
examples/animation/gallery.sh          # test, capture target/gallery.png
examples/animation/gallery.sh --serve  # interact at http://127.0.0.1:8028/
```

The [runner](../gallery.sh) packages committed sources with host files,
installs and audits only assets, animation, gfx and their dependencies,
and builds a separate workspace outside the checkout. The workspace member
list comes from the installer. The app explicitly depends on bloodshot
for the public mesh, selection and transform types.

## Adapt the app

1. Set the node, primitive and optional clip in [prepare](app.blood.in).
   The native cooker uses `assets.prepare_glb` for material and image
   selection, `assets.cook_skin` for skeletal clips and `assets.cook_morph`
   for morphs. [run.py](run.py) writes the [versioned records](../../assets/COOKING.md)
   alongside a job list with dimensions, tints and content-addressed images.
   The two checkerboard parts share one image. GLBs stay outside the web root.
2. Supply normalized phases and a graph weight to `sample`. For each
   rig, `assets.load_cooked_skin` restores the mesh and CLP1. Sample the
   first pose and the current local pose into adjacent slices. The app
   passes its own single blend operation and 0.8 weight to
   `animation.pose_graph`, then builds a palette with `animation.pose_skin`.
   The hold button selects the cached phase-zero vertices for both rigs.
3. For the other draws, `assets.load_cooked_morph` restores the mesh and
   MRP1. Use `animation.morph_weights` for the cube's authored channel.
   The two unanimated parts take phase directly as their weight.
   Apply deltas to positions and normals, then normalize normals.
4. Allocate one 32-byte `gfx.Vertex` per vertex per phase and a single
   u32 index array per job. [gallery.js](gallery.js) copies out the results
   before releasing WASM buffers, fits a camera across the entire clip and
   submits indexed WebGPU draws via the installed `meshTarget`. Scrubbing
   coalesces pending requests. Changed draws replace immutable GPU buffers.
   The page releases targets and the device on exit.

These trusted fixtures use a 1 MiB cook buffer, at most 32 phases, 26 nodes,
24 joints and, for morph draws, 24 vertices and two targets. Update the
scratch arrays and job dimensions together when changing inputs. The
evaluation loops assert zero Blood heap allocations after restore. Decode,
frame copies, texture preparation and draw setup allocate separately.
Deformation runs on the CPU. This is a nine-sample viewer with base color
and simple lighting. It does not evaluate PBR or benchmark live playback.

## Validation

The test compares all native and WASM vertex components and indices before
display transforms, rejects short buffers and verifies a zero blend holds
the first skeletal pose. In Chromium SwiftShader the maximum component
difference was zero. Returning from hold reproduced every midpoint pixel.
Times are native medians of nine calls, each restoring one pair and evaluating
nine phases including output writes. Changed pixels exceed 16 in an RGB
channel between phase zero and midpoint.

| Draw | Vertices | Native ms | Changed pixels |
| --- | ---: | ---: | ---: |
| CesiumMan | 3273 | 1.790 | 11513 |
| Fox walk | 1728 | 0.836 | 2688 |
| AnimatedMorphCube | 24 | 0.009 | 12266 |
| MorphPrimitivesTest red | 21 | 0.005 | 3128 |
| MorphPrimitivesTest green | 9 | 0.005 | 5435 |

## Image credits

Adapted poses, transforms and lighting from
[Khronos glTF Sample Assets](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models).
CesiumMan © 2017 Cesium (logo retains its trademark terms), Fox rig and
animation by tomkranis (2014), conversion by AsoboStudio and scurest (2017),
and MorphPrimitivesTest by ft-lab (2018) are
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Fox model by PixelMannen (2014) and AnimatedMorphCube by Microsoft (2017)
are [CC0](https://creativecommons.org/publicdomain/zero/1.0/).
