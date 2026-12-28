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
examples/animation/gallery.sh --native # also capture target/gallery-native.png
examples/animation/gallery.sh --serve  # interact at http://127.0.0.1:8028/
```

For optional [native rendering](native.py) install NumPy, run
`scripts/bgpu.sh` and provide a Vulkan device. For the software run here,
Chromium supplied
`VK_ICD_FILENAMES=/usr/lib/chromium/vk_swiftshader_icd.json`.

The [runner](../gallery.sh) packages committed sources with host files,
installs and audits only assets, animation, gfx and their dependencies,
and builds a separate workspace outside the checkout. The workspace member
list comes from the installer. The app explicitly depends on bloodshot
for the public mesh, selection and transform types.

## Keep an editable project

The [optional fetcher](../../../scripts/conformance/gallery-assets.py)
downloads just the four [credited samples](#image-credits) at the pinned
revision, checks their SHA-256 hashes before writing and refuses to
overwrite mismatches. Skip the fetch if the files are already present.
The gallery runner itself stays offline. Use the Linux prerequisites
above, then run from the repository root.

```sh
scripts/bootstrap.sh
export PATH="$PWD/.tools/blood:$PATH"
python3 scripts/conformance/gallery-assets.py
project=$(mktemp -d)/gallery
examples/animation/gallery.sh --project "$project"
cd "$project"
./build.sh
./build.sh --serve
```

Visit [the local player](http://127.0.0.1:8028/) and use Ctrl+C to stop.
For native and browser checks together use `./build.sh --native` with
`WGPU_HOME` set to the prefix from `scripts/bgpu.sh`. Edit `app/app.blood` or `gallery.js`
inside the retained project. Each rebuild checks the samples and SDK,
compiles a fresh native library and WASM module in temporary storage,
and keeps the resulting captures beside the application. The live player
serves the cooked web files from a loopback address. The source GLBs
and the local kit archive remain outside the web root.

The lock in `audit.json` must contain exactly four Blood packages and
only `mesh.js` and `mesh.wgsl` for browser graphics,
and the native Blood renderer that `--native` uses. No physics, window loop,
or optional world storage is installed. `CREDITS.md` travels with the
project. The local kit has no project-wide redistribution license.

## Adapt the app

1. Set the node, primitive and optional clip in [prepare](app.blood.in).
   The native cooker uses `assets.prepare_glb` for material and image
   selection, `assets.cook_skin` for skeletal clips and `assets.cook_morph`
   for morphs. [run.py](run.py) writes the [versioned records](../../assets/COOKING.md)
   alongside a job list with dimensions, tints and content-addressed images.
   The two checkerboard parts share one image. GLBs stay outside the web root.
2. Pass the mesh and companion motion record to `retain_clip` with a
   caller-owned index array. Keep its nonzero u64 key (BigInt in JS).
   The input bytes can now be freed. Supply the key, normalized phases,
   graph weight and output slice to `sample`. For each
   rig, `assets.load_cooked_skin` restores the mesh and CLP1. Sample the
   first pose and the current local pose into adjacent slices. The app
   passes its own single blend operation and 0.8 weight to
   `animation.pose_graph`, then builds a palette with `animation.pose_skin`.
   The hold button evaluates phase zero for both rigs while morphs continue.
3. For the other draws, `assets.load_cooked_morph` restores the mesh and
   MRP1. Use `animation.morph_weights` for the cube's authored channel.
   The two unanimated parts take phase directly as their weight.
   Apply deltas to positions and normals, then normalize normals.
4. Allocate one 32-byte `gfx.Vertex` per vertex per phase and a single
   u32 index array per job. [gallery.js](gallery.js) reuses a single
   WASM output block per draw. Call `meshTarget.update(vertices)` before
   `submit`. The full replacement must contain exactly the original number
   of finite f32 components. It is copied into the existing GPU vertex
   buffer. Indices, material, depth and pipeline survive each update.
5. Drive phase from caller time. The Play button uses a four-second loop
   and the requestAnimationFrame timestamp. Dragging the slider pauses
   playback and seeks. The host coalesces pending seeks and waits for
   queue completion before scheduling another frame. Call `release_clip`
   when done, free output storage and close the targets.

The app uses a 1 MiB cook buffer, at most 50 phases per batch, 26 nodes,
24 joints and, for morph draws, 24 vertices and two targets. Update the
scratch arrays and job dimensions together when changing inputs. The
cooker evaluates 11 poses for camera bounds. Only test mode writes native
reference frames. Interactive draws always evaluate the requested phase.

## Validation

The runner compares every vertex component and index at 11 phases.
The largest native vs WASM difference was zero. It checks stale handles,
invalid phases, weights and buffer sizes, playback, rapid seeks and
independent skeletal hold/resume. Chromium and the native check both used
SwiftShader and the installed mesh shader. Native offscreen readback
checks all five draws change from phase 0.0371 to 0.5643 and return
pixel-exactly to the first phase.

![Native offscreen draws at two phases](gallery-native.png)

## CPU sampling cost

Each row measures a batch of independently phased CesiumMan instances
sharing a decoded clip and rig (3,273 vertices, 19 joints). The caller
changes every phase each iteration. Times in ms cover the FFI call,
graph, palette, CPU deformation and vertex writes. They exclude restore,
time preparation, camera fit, uploads and drawing. Each run warms 10
batches and times 100. Browser timer resolution is about 0.1 ms.

| Rigs | Native p50 / p95 / p99 | WASM p50 / p95 / p99 | Output bytes | Native RSS KiB before → after | WASM linear bytes |
| ---: | --- | --- | ---: | ---: | ---: |
| 1 | 0.13 / 0.19 / 0.50 | 0.2 / 0.3 / 0.6 | 104,736 | 25,652 → 25,660 | 1,966,080 |
| 10 | 1.36 / 1.62 / 1.74 | 1.5 / 1.8 / 2.0 | 1,047,360 | 25,680 → 25,680 | 3,014,656 |
| 50 | 6.97 / 9.77 / 17.77 | 7.6 / 8.7 / 9.4 | 5,236,800 | 29,616 → 29,616 | 7,208,960 |

RSS includes Python and its buffers. WASM linear capacity stayed fixed
within each timed run. The sample function asserts zero Blood heap
allocations including handle access. JS, driver and GPU memory are outside
this check. Only the five gallery meshes are drawn. These CPU timings
cannot establish a hardware frame rate.

## Image credits

Adapted poses, transforms and lighting from
[Khronos glTF Sample Assets](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models).
CesiumMan © 2017 Cesium (logo retains its trademark terms), Fox rig and
animation by tomkranis (2014), conversion by AsoboStudio and scurest (2017),
and MorphPrimitivesTest by ft-lab (2018) are
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Fox model by PixelMannen (2014) and AnimatedMorphCube by Microsoft (2017)
are [CC0](https://creativecommons.org/publicdomain/zero/1.0/).
