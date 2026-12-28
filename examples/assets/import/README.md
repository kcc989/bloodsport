# From GLB to independently loaded skin, material and animation

Run from the checkout after bootstrap with Blood 0.0.25, Python 3,
Playwright, Chromium at `/usr/bin/chromium` and sha256sum.

```sh
examples/assets/import.sh --fetch
# Or supply an archive built with scripts/sdk.py and cached GLBs.
examples/assets/import.sh /path/to/kit.tar.gz
```

The [runner](../import.sh) builds a kit from committed HEAD by default.
It installs and audits only assets, animation and the transitive Bloodshot
core, then copies the app into an independent temporary workspace.
The app builds from the installed SDK. The runner uses local files under
`target/assets/` first. Only `--fetch` enables fixed, hash-pinned fixture
downloads to the temporary workspace. Neither SDK import nor playback
resolves paths or fetches dependencies.

## Adapt the application

Copy [native](native) and [reader](reader) next to the installed `sdk/`
and add them to the generated workspace members as in the runner. Build
`blood build importer.main -o cook` and `blood build reader --target
wasm32-unknown-unknown --emit cdylib -o reader.wasm`. For each selection,
run the native cooker from a **new directory** containing `source.glb`
and a `request.json` such as the following for either pinned asset.

```json
{"node":2,"part":0,"clip":0}
```

The node is a skinned mesh **node index**, independent of the mesh index.
Use null for a rest pose. The example takes a trusted local GLB and gives
material preparation an 8 MiB binary budget. This does not cap the source
file or total process memory. The example writes individual files atomically,
so publish the directory only after a successful exit.

1. [Native import](native/main.blood) calls `assets.cook_skin` and
   `skin_manifest` for BMAS mesh and CLP1 animation. The [schema 1
   manifest](../COOKING.md) pins the source, selection and payloads.
   `cook_skin_material` uses the same selection. It writes a separate
   schema 1 `material.json` and optional original PNG/JPEG `base.image`.
   Existing skin-only consumers need no changes.
2. Authenticate both manifests through your distribution channel.
   `read_manifest` and `read_skin_material` check structure and linkage
   by selection and mesh digest. Matching hashes alone do not authenticate
   the metadata. `load_manifest_mesh` checks and decodes the bind mesh
   without requesting a clip or image.
3. Use `image_format` to decide whether to request an image. Check
   `image_bytes` against the application budget before fetching and
   `verify_skin_image` before decoding. Use a bounded PNG/JPEG decoder or
   the [offline texture cooker](../../../packages/assets/TEXTURES.md).
   RGB is sRGB, alpha linear. Multiply decoded linear RGB by the linear
   base factor. OPAQUE ignores coverage. For top-first images sample
   `(u, 1-v)` from BMAS UV0 with repeat addressing. Filter choice belongs
   to the application. BMAS fills absent UVs with zero pairs, so check
   `has_uv0` for source provenance. No image means use factors alone.
4. [Playback](reader/reader.blood) uses `load_manifest_skin` and sizes
   pose buffers from `skin_metadata`. Call `sample_skin` with application
   seconds and `skin_positions` with the resulting palette. The test
   reloads per call to exercise validation. For playback retain the rig
   and scratch buffers across frames. The example reports base red,
   metallic, roughness, UV presence, vertex count and mean displacement
   from bind positions in model units. It does not render or decode JPEG.

## Profile and checks

This companion targets opaque triangle skins with core base, metallic,
roughness, emissive and double-sided factors and at most one embedded
base-color map using identity UV0 and repeat wrap. It rejects nonopaque
modes, additional core maps, material extensions, external images, vertex
colors, morph targets and required extensions. Use the lower-level
[prepared channel APIs](../README.md) for richer materials. Optional
extensions outside this profile can fall back to core glTF semantics.
The standard lit adapter still rejects BLEND.

The [browser test](check.py) serves only the WASM reader and cooked output
on loopback. It checks missing UV provenance, the embedded image against
the source buffer view, cross-linked metadata, bad schema and factors,
corrupted payloads, and native rejection of BLEND and normal-map variants.
Native and Chromium sample 0, 0.37 and 0.8 seconds. RiggedSimple has
160 vertices and no UVs or image. CesiumMan has 3,273 vertices and a
157,013-byte embedded JPEG. Maximum measured difference across the six
reported values was below 0.00000024. This comparison does not establish
a per-vertex bound.

[Models and hashes](samples.sha256) from Khronos glTF-Sample-Assets
[at the pinned revision](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models)
are RiggedSimple and CesiumMan, © 2017 Cesium,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The test generates cooked derivatives and changes material JSON locally
for rejection checks. No fixture binaries ship in the source kit.

## Render the cooked base image

Run `examples/assets/import/render.sh` for a second, offline application
test. It builds a fresh host kit, installs the mesh adapter and texture
cooker, then audits the installed tree before and after the run. Supply
`target/assets/RiggedSimple.glb` from the pinned Khronos
[GLB](https://github.com/KhronosGroup/glTF-Sample-Assets/raw/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/RiggedSimple/glTF-Binary/RiggedSimple.glb)
and `target/Knight.glb` from [KayKit Adventurers 1.0](https://github.com/KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0/blob/672074b73ba276876a19e8816ecdc5241817ab47/addons/kaykit_character_pack_adventures/Characters/gltf/Knight.glb).
The latter model, animations and texture are by Kay Lousberg, CC0.
The runner checks both hashes. Install NumPy, Pillow and Python wgpu
0.31.1 in addition to the prerequisites above.

```sh
# Optional Linux software adapter used for the recorded comparison
export WGPU_BACKEND_TYPE=Vulkan
export VK_ICD_FILENAMES=/usr/lib/chromium/vk_swiftshader_icd.json
examples/assets/import/render.sh
```

| RiggedSimple, clip 0 | Knight, Running_A |
| --- | --- |
| ![Green two-joint skinned mesh](render/import-RiggedSimple-0.png) | ![Textured Knight in stride](render/import-Knight-0.png) |
| ![Bent mesh after sampling](render/import-RiggedSimple-1.png) | ![Second Knight stride](render/import-Knight-1.png) |

The [host](render/render.py) cooks the six Knight nodes 50–55 at clip 48.
Each selection keeps its own mesh, clip and material metadata. It verifies
the shared base image hash and tint before batching. The installed
`cook_texture.cook` decodes one embedded PNG to BMAS RGBA8 and a texture
manifest. Neither GLB nor PNG is served to Chromium. The image-free
RiggedSimple draw uses the authored green tint with a neutral white
texel and requests no texture files.

[Blood](render/draw.blood) reads the material and links its encoded
image hash to the texture manifest through `assets.read_skin_texture`.
The manifests are trusted inputs. A staging catalog accepts at most
32 KiB per supply and checks the full artifact digest. The host supplies
already-fetched data, so the chunk limit does not bound network transfers
or total memory. Only a matching BMAS layout and dimensions allow the
new pixels to replace the caller's committed buffer. Missing, truncated
and corrupt candidates leave both the previous pixels and the visible
target intact. Native checks also reject stale image dependencies and a
textured material without UV0.

The [browser](render/view.js) uses the installed `meshTarget` and updates
skinned positions, inverse-transpose normals and top-first UV0 at two
times. The [native harness](render/gpu.py) uses the same mesh shader.
The test writes four Chromium captures under `target/import-*.png`,
checks a vertex probe per frame and compares the complete captures to
native readback. This basic shader applies diffuse light and tint directly
to normalized texture values with nearest clamp sampling. It does not
implement linear-light glTF shading, metallic-roughness, sampler fidelity
or transparent materials. The app reloads each rig per sample and retains
the uploaded texture. No frame-rate claim follows from this test.

In the SwiftShader comparison the first three frames matched exactly.
The second Knight frame differed by one channel level at one pixel.
Between poses, 7,360 RiggedSimple pixels and 18,199 Knight pixels changed
by more than 12 levels in at least one RGB channel.

## Compare the installed lit and diffuse renderers

Run `examples/assets/import/render.sh --lit-base-level` with the inputs
above, Clang with C23 embed support and wgpu-native v29.0.1.1 under
`.tools/wgpu-v29.0.1.1` or `WGPU_HOME`. This installs both `mesh` and
`lit` graphics adapters. The original command keeps its mesh-only setup.

**Sampler choice.** Knight specifies LINEAR_MIPMAP_LINEAR (9987).
The lit shader samples level zero. This flag explicitly permits replacing
9987 with level-zero linear sampling for this preview. The host checks
source samplers before cooking, since the cooked companion has no filter
field. It rejects 9987 without that permission, nearest and mixed filters,
non-repeat wrap, MASK and BLEND. Unspecified filters use linear sampling.
The lit preview requires UV0 in [0,1], with identity transform.

The [Blood material packer](render/light.blood) uses the same sampled
pose and camera as the diffuse draw. It converts the verified linear
tint, metallic, roughness and emission to `gfx.SurfaceMaterial`, then
calls `gfx.material_frame`. The installed shader samples the base image
as sRGB and applies directional GGX lighting, ambient light, a shadow
map, exposure and display encoding. Knight's six parts share one material
and use `assets.opaque_faces` to reverse back-face winding and normals.
RiggedSimple has no base map. Neither asset supplies normal, ORM or
emissive maps. The companion rejects these maps, so their sampling is
disabled. See [the multi-map example](../README.md) for those channels.

The [native capture](../paint/draw.c) shares the existing material test
harness. Chromium uses the installed `litTarget`. Both pass pre-skinned
geometry through the public surface-frame interface with one identity
joint and zero morph weight. The test rebuilds immutable lit geometry for
each capture. It checks replay after failed texture replacement, vertex
samples, material packet factors, animated pixel changes and native/browser
agreement. Lighting and texture filtering both differ from the diffuse
preview. This is a visual comparison, not a throughput measurement.

| Diffuse | Lit at the same time |
| --- | --- |
| ![Knight diffuse](render/import-Knight-0.png) | ![Knight lit](render/import-lit-Knight-0.png) |
| ![Knight second pose](render/import-Knight-1.png) | ![Knight second pose lit](render/import-lit-Knight-1.png) |
| ![RiggedSimple diffuse](render/import-RiggedSimple-1.png) | ![RiggedSimple lit](render/import-lit-RiggedSimple-1.png) |

All four lit SwiftShader captures matched native and Chromium byte for
byte. Knight's two lit poses differed at 16,402 pixels by more than 12
levels in at least one channel. Against the corresponding diffuse frames,
23,248 and 23,300 pixels differed by more than 20 levels.
