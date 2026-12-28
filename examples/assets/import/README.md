# From GLB to independently loaded skin, material and animation

For your own model, start with the [offline importer quickstart](MODELS.md).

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
material preparation an 8 MiB default binary budget. This does not cap the source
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

Schema 1 targets opaque triangle skins with core base, metallic,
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
The logo in CesiumMan is © 2015 Cesium and subject to its
[separate trademark notice](https://github.com/KhronosGroup/glTF-Sample-Assets/blob/6927e3f720516e33929f0361d564a2c075f4b3d2/LICENSES/LicenseRef-LegalMark-Cesium.txt).
The model license grants no independent right to reuse that mark.
The test generates cooked derivatives and changes material JSON locally
for rejection checks. No fixture binaries ship in the source kit.

## Render the cooked base image

Run `examples/assets/import/render.sh` for a second, offline application
test. It builds a fresh host kit, installs the mesh adapter and texture
cooker, then audits the installed tree before and after the run. Supply
`target/assets/RiggedSimple.glb` from the pinned Khronos
[GLB](https://github.com/KhronosGroup/glTF-Sample-Assets/raw/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/RiggedSimple/glTF-Binary/RiggedSimple.glb)
and `target/Knight.glb` from [KayKit Adventurers 1.0](https://github.com/KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0/blob/672074b73ba276876a19e8816ecdc5241817ab47/addons/kaykit_character_pack_adventures/Characters/gltf/Knight.glb).
The latter model, animations and texture are by Kay Lousberg,
[CC0 1.0](https://github.com/KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0/blob/672074b73ba276876a19e8816ecdc5241817ab47/LICENSE.txt).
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
emissive maps. Schema 1 rejects these maps, so their sampling is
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

## Opt into skin material schema 2

For a skinned primitive with additional maps, include `"channels":true`
in the native cook request. The mesh and clip manifest stays at version
1. The separate material record becomes version 2. Use the lit viewer
for this profile. The original reader rejects version 2, and the new
reader accepts legacy version 1 records even when `maps` is absent.

1. Call `assets.cook_skin_channels(source, manifest, budget)`. Each
   `result.info.maps[i]` describes the encoded image in
   `result.maps[i].bytes`. The native example writes these to
   `normal.image`, `orm.image` and `emissive.image` when present.
   The base image and linear factors keep their existing fields.
2. Cook each image independently with the offline texture cooker.
   Authenticate the material, skin and texture manifests. At runtime,
   call `assets.read_skin_channels(json, manifest)` and use the slot
   names to select dependencies. For each map, call
   `assets.read_skin_map(info, slot, texture_json)` to check the source
   digest and decoder key. Use `read_skin_texture` for base color.
3. Check each BMAS digest with the catalog, then its layout and
   dimensions before publishing. The [viewer](render/view.js) stages
   all referenced maps before drawing. It rejects missing, truncated,
   swapped or corrupt data and checks that failed updates preserve the
   displayed pose. A partial set of dependencies cannot replace the
   active material.

| Slot | Interpretation | Meaning of amount |
| --- | --- | --- |
| normal | Linear tangent-space XYZ | XY scale from 0 to 8 |
| orm | Linear occlusion, roughness, metallic in RGB | Ambient occlusion strength from 0 to 1, zero without AO |
| emissive | sRGB multiplied in linear light by the emissive factor | 1 |

**Limits.** Use embedded PNG or JPEG, opaque materials, identity UV0,
repeat addressing and linear filters. Unspecified filters select linear.
Schema 2 rejects explicit mip filters even when the preview allows the
legacy Knight override. AO must reference the same texture index as
metallic-roughness. Independent AO, UV1 and material extensions fail
the cook. The viewer additionally requires UVs in [0,1] and batches
identical materials only. It regenerates corner tangents on the sampled
mesh. The explicit axis fallback approximates the basis on collapsed
UVs, which affect 457 of the 4,148 original Knight triangles.

### Reproduce the mapped comparison

The same `--lit-base-level` command also runs a [synthetic material
test](render/maps.py) on a temporary copy of the pinned CC0 KayKit
Knight. The added 128×128 normal waves, striped ORM and cyan emission,
changed factors and linear sampler are test inputs. The original rig,
clip, base image and geometry are unchanged.

| First pose | Second pose |
| --- | --- |
| ![Mapped Knight](render/import-lit-MappedKnight-0.png) | ![Mapped Knight in motion](render/import-lit-MappedKnight-1.png) |

At 384×384, both mapped poses matched exactly between native and Chromium
on SwiftShader. Between poses, 18,289 pixels changed by more than 12 RGB
levels in at least one channel. Replacing one texture at a time with a
flat normal, white ORM or black emission changed 19,953, 27,023 and
5,045 first-pose pixels respectively by more than two levels. These
checks demonstrate channel use on a software backend. They do not
establish hardware performance or conformance to a reference PBR renderer.

## Authored normal and ORM maps on a skinned garment

Use the lit dependencies above and the original
[Alien GLB](https://github.com/BabylonJS/Assets/blob/45ed004fdd76b7291b6ce89c511554ecd1ca1eb5/meshes/alien.glb)
from Babylon.js Assets. The [source repository](https://github.com/BabylonJS/Assets/blob/45ed004fdd76b7291b6ce89c511554ecd1ca1eb5/README.md)
licenses this sample under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The two captures below are adapted from that work under the same license.
They isolate and reframe the garment, regenerate tangents and apply the
SDK lighting. The repository here includes the captures and test code.
Download the GLB separately. The runner verifies its SHA-256 offline.

```sh
mkdir -p target/assets
curl -fL https://raw.githubusercontent.com/BabylonJS/Assets/45ed004fdd76b7291b6ce89c511554ecd1ca1eb5/meshes/alien.glb -o target/assets/alien.glb
examples/assets/import/render.sh --authored
```

| Clip 0 at 3.94 seconds | Clip 0 at 5.13 seconds |
| --- | --- |
| ![Garment and turned collar](render/import-lit-alien-0.png) | ![Garment with collar turned back](render/import-lit-alien-1.png) |

The app selects the collar, clasp and shirt, nodes 1, 2 and 5. Each uses
skin 1 and material 0. Only the collar visibly moves in this selection.
To cook the shirt alone, use this request with the same source file.

```json
{"node":5,"part":0,"clip":0,"channels":true,"budget":16777216}
```

The 16 MiB preparation budget covers the binary chunk. Each 2048×2048
image takes another 16 MiB decoded. The viewer retains CPU and GPU copies
and stages candidate buffers for rollback. Allow additional working memory.
The three original PNGs supply base color, packed ORM and normals. No
emissive texture is present. The file specifies no samplers, so the
profile uses linear repeat at level zero. All three textures use UV0.
The [fixture tests](render/authored.py) change just the normal channel
to use UV1, nearest magnification, mip filtering or clamp addressing in
separate negative cases. Each incompatible cook must fail.

Clip 0 also animates morph weights on the excluded head. Skin selection
checks references on other nodes' weight tracks and skips those tracks
because they do not affect joint transforms. It retains the TRS tracks.
Clip duration here follows the retained TRS keys. This import does not
validate or export the other meshes' morph payloads. Selecting the head
with this clip still fails in the skin-only API. Use the separate
[morph path](../../animation/morph/README.md) for weight animation.

The test checks all 2,953 sampled vertices against a float64 cubic
quaternion and inverse-bind calculation. The largest position error
was below 2×10⁻⁸ model units. The browser checks the complete normalized
position, normal and UV streams against native within 10⁻⁵ and repeats
the draw after rejected uploads. Both 384×384 captures matched native
SwiftShader byte for byte. Across poses, 884 pixels changed by more
than 12 levels. Neutralizing normals or ORM alone changed 14,515 or
29,985 first-pose pixels by more than two levels respectively.

## Full eight-mesh rig and facial animation

Run `examples/assets/import/render.sh --full-rig` with the same pinned
Alien file and dependencies as the garment test. The runner selects
all eight skinned nodes, all four skins, the single shared material and
clip 0. The three images below are adaptations of **Alien by Babylon.js
Assets** under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
with [source and license information above](#authored-normal-and-orm-maps-on-a-skinned-garment).
They use the SDK camera, lighting, tangent reconstruction and explicit
vertex tint approximation described below. The middle image sets facial
weights to zero for comparison.

| 3.94 s | 5.13 s, zero facial weights | 5.13 s, authored weights |
| --- | --- | --- |
| ![Turned head](render/import-full-lit-alien-0.png) | ![Same joints without facial deformation](render/import-full-lit-alien-neutral.png) | ![Authored smile](render/import-full-lit-alien-1.png) |

### Cook and restore one part

For the head, place this request alongside the unmodified `source.glb`.

```json
{"node":0,"part":0,"clip":0,"budget":16777216,"bundle":true,"morph":true,"white_limit":0}
```

For nodes 1 through 7, set `morph` to false. Use `white_limit` 0.008
for the eyes, shirt plate and teeth if the approximation is acceptable.
The exact default of zero rejects those four selections. The textured
lit path has no additional vertex tint input. The cooker checks every
linear RGB multiplier before treating it as white. It stores the
largest absolute channel difference as `white_error`, at most 2/255
here. This bound applies to the multiplier, not the final pixels.
OPAQUE ignores alpha. The schema 2 sampler, map and UV constraints
continue to apply.

1. Call `assets.cook_skin_bundle(source, key, budget, morph, white_limit)`
   once per primitive. Store its skin manifest, BMAS mesh and CLP1 clip
   separately from the schema 3 material JSON and optional MRP1 record.
   Preserve every part's manifest even when all maps can be shared.
   The head has a 604,036-byte morph record. A selection that requests
   missing targets or omits existing targets fails.
2. Authenticate both manifests. Read the material with
   `assets.read_skin_surface(json, manifest, white_limit)` and use its
   `morph_bytes` and `morph_sha256` to plan delivery. Restore using
   `assets.load_skin_bundle(manifest_json, material_json, mesh, clip, record, white_limit)`.
   Supply an empty record only for parts without morphs. The loader
   checks payload sizes, hashes and the MRP1 link to the clip. The
   skin-only reader cannot check a separate morph dependency. The old
   material readers reject schema 3.
3. Sample the joint palette and morph weights at the same caller time.
   [The viewer](render/draw.blood) applies position and normal deltas
   before skinning. It rebuilds tangent frames from the deformed geometry
   and UVs instead of using authored tangent deltas. It batches only
   compatible material bindings. The next example demonstrates opaque
   material ranges without textures. This viewer rebuilds each pose.

The [independent reference](render/authored.py) evaluates the two LINEAR
facial channels, cubic joint rotations, inverse binds and blended normal
transforms for 13,429 vertices. At 5.13 s the first weight is about
1.00018 and remains unclamped. Across both authored samples, maximum
component differences were below 9×10⁻⁸ model units for positions and
2×10⁻⁷ for normals. The browser compares the complete frame streams
with native, rejects missing, truncated and corrupt morph replacements,
then redraws the committed pose. Native checks also exercise stale
material links and stricter color limits. Switching facial weights off
at fixed time changed 3,837 pixels by more than 12 levels in at least one
RGB channel. Restoring the weights reproduced the original image.

The two authored captures and the zero-weight control matched byte for
byte between native and Chromium on SwiftShader. Hardware performance
and agreement on other GPU drivers remain unverified.

## Caller-ordered opaque materials

The installed lit viewer accepts up to eight opaque material ranges with
independent base color, metallic, roughness, emission and sidedness.
Use the same lit build dependencies as above. For a three-material
example, download the following pinned test rig once.

```sh
mkdir -p target/assets
curl -fL https://raw.githubusercontent.com/godotengine/godot-demo-projects/64e8cd6dd1495acf1dfa1461d632b9b18abeab0e/3d/ragdoll_physics/characters/mannequiny.glb -o target/assets/mannequiny.glb
examples/assets/import/render.sh --groups 2,0,1
```

The optional order argument must be a permutation of this rig's three
primitive indices. The default is `2,0,1`. The runner checks the file
digest, installs a fresh source kit and calls the [model CLI](MODELS.md)
for node 45, clip 5. It supplies each selected part's own manifests,
mesh, clip and index count in caller order. [Blood](render/light.blood)
expands each range's back faces immediately after its front faces, then
submits the partition with `gfx.material_frame`. Native and browser hosts
use the returned packet length and the same public shader.

| Run at 0.07 seconds | Run at 0.33 seconds |
| --- | --- |
| ![Mannequin running](render/import-lit-mannequiny-0.png) | ![Mannequin in the next stride](render/import-lit-mannequiny-1.png) |

**Attribution.** Mannequiny © 2020 GDQuest and contributors
([source and notice](https://github.com/godotengine/godot-demo-projects/blob/64e8cd6dd1495acf1dfa1461d632b9b18abeab0e/3d/ragdoll_physics/characters/mannequiny.LICENSE.md)).
The captures use [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
They show the supplied animation with SDK camera, lighting and the
following tint approximation. The GLB itself stays outside the kit.

**Limits.** This multi-range path rejects texture maps. The single
shared textured path retains its identity UV0 and linear repeat rules.
The mannequin has no material textures. UV1 and COLOR_1 do not drive
these materials. The test projects COLOR_0 to white using a 0.009
linear channel tolerance for this fixture only. The third primitive's
maximum error is about 0.008898 and the test verifies rejection at
0.008. Material names are labels, not color overrides. The three
authored materials differ in metallic and roughness factors.

The test checks per-material packet factors and end offsets, verifies
each corner's source position, and rejects incomplete, misaligned and
oversized range lists. It changes one material's tint at a time in
native control renders to confirm each group is visible.

The default order expanded 12,597 vertices into 23,484, 59,148 and 360
index entries across the three ranges. In first-pose controls, changing
each tint to red affected 463, 10,281 and 28 pixels respectively by more
than two channel levels. Both poses matched byte for byte between native
and Chromium SwiftShader. A second run with `--groups 1,2,0` moved the
range boundaries and reproduced both complete images exactly. These
results cover this opaque fixture on software rendering.
