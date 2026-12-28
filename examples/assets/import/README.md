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
