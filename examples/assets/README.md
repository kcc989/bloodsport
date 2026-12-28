# Static scene and material inspection

Run `examples/assets/run.sh` after bootstrap with Blood 0.0.25, Python 3,
curl and sha256sum. This optional native check stages just the assets
package and Bloodshot. It downloads three public models in four sample variants to temporary storage,
or uses hash-matching copies in `target/assets`. No sample assets ship in
this repository. The ordinary animation test includes an offline scene.

[main.blood](main.blood) loads a default or explicitly numbered scene.
`assets.load_scene` returns one placement per triangle primitive with the
node ID, mesh ID, primitive index, world transform, optional material ID,
base RGBA, metallic and roughness factors and optional base texture range.
Without a declared default, scene zero is used. Cache geometry by mesh and
primitive with `assets.load_glb`. Use `assets.load_colors` for linear RGBA
(float32 or normalized uint8/uint16, absent returns an empty vector).
Geometry stays in mesh coordinates. The mesh reader flips V.

`assets.load_external_scene` and `assets.load_external_mesh` accept JSON,
the exact declared buffer URI and caller-provided bytes. The application
authorizes and resolves the URI. The SDK never opens a path or fetches a URL.
For a GLB, image ranges refer to the complete GLB. For an external buffer,
they refer to that buffer. Check the PNG/JPEG signature and bounds in the
reader, then pass the encoded range to an application-selected decoder.
Retain the original bytes until done. Inspecting placement metadata does
not validate all mesh data or decode pixels.

For a separate image file, `part.external` supplies an image reference.
Use `assets.image_uri(document, ref)` to read the literal identifier and
resolve it through an application allowlist. Treat even relative paths as
untrusted. Never pass a document URI directly to filesystem or network
operations. `assets.check_image(document, ref, uri, encoded)` verifies
the literal URI, encoded byte count (8 bytes to 32 MiB), PNG/JPEG magic
and an optional declared MIME type. Its returned range refers to the
separate encoded file. Full decoding and content hashes are separate.
The SDK never follows links or decodes data URIs. URI metadata is capped
at 4096 UTF-8 bytes. The native example uses both the GLB and original
external JSON, binary and PNG distribution of BoxTextured.

Scope is static TRIANGLES with one buffer and optional base
texture on TEXCOORD_0. No required
extensions, full material shading, filter settings or alpha mode handling.
Use the separate skin loader for animated nodes. Budget trusted inputs
before parsing.

## Import feature matrix

| Input or operation | Checked path | Limits |
| --- | --- | --- |
| Indexed and unindexed triangles | GLB, external JSON + one BIN | Float32 positions, optional normals, UV0, generated normals |
| Static scene | Selected scene, hierarchy, matrix or TRS, multiple instances and materials | Base RGBA, metallic, roughness, texture on UV0, optional base-color KHR_texture_transform and wrap modes |
| Prepared texture channels | UV0 and UV1, optional per-slot transform and factors | Five core texture slots, [lit example](#shading-imported-material-ranges) omits AO |
| [Normal-map tangents](#regenerating-normal-map-tangents) | Per-corner frames from transformed UVs | Triangle meshes, explicit handling of singular UVs |
| Vertex colors | GLB, float32 RGB and normalized uint8/uint16 RGBA | Dense COLOR_0 only |
| Sparse positions | GLB and external JSON, dense and implicit zero bases | Static float32 VEC3 only |
| Base texture | Embedded PNG, external PNG, generated JPEG, RGBA8 cook | PNG/JPEG signatures, optional offline Pillow host |
| Skin | GLB and external JSON + one BIN, inverse binds, interleaved joints and normalized or float weights | Up to four influences, one selected primitive per result |
| Animation | GLB and external JSON + one BIN, translation, rotation and scale, STEP, LINEAR and CUBICSPLINE | Explicit clip IDs and time, separate morph API |
| [Morphs](../animation/morph/README.md) | GLB, dense position, normal and tangent deltas plus weights | One node and primitive, optional skeletal pose |
| Prepared input | Sparse morphs, sparse JOINTS_0 and WEIGHTS_0, two external buffers | Explicit budget, dense expansion at preparation |
| Unsupported | Compression extensions, sparse matrices | No general glTF validation or extension fallback |

## Base-color UV transforms

For a textured placement returned by `assets.load_scene`,
`assets.load_external_scene` or `PreparedGltf.material`, read the two
affine rows in `part.base_uv`. They map **glTF** UVs into top-first image
coordinates. To bake directly from the matching Bloodshot mesh, call
`assets.cook_base_uv(part,mesh)?`. This returns a new stream in vertex
order and leaves indices and other channels unchanged. Cache by primitive
and material transform when sharing geometry. Alternatively call
`bloodshot.base_texel_uv(part.base_uv,mesh.uvs[i])?` per vertex. Both
helpers undo the mesh reader's V flip before scale, counterclockwise
rotation in UV space and offset. Let the sampler wrap after interpolation.

The ScenePart [KHR_texture_transform](https://github.com/KhronosGroup/glTF/tree/main/extensions/2.0/Khronos/KHR_texture_transform)
path covers static `pbrMetallicRoughness.baseColorTexture` only.
The extension's `texCoord` overrides the texture's selection. Only effective
set zero is supported. Missing transforms are identity. Malformed pairs
and unsupported sets fail scene import. Required extensions remain rejected
because the importer does not support every use of the extension. No animation, tangent adjustment or new disk format is implied.
The pinned Bloodshot JSON schema substitution is checked by
[verify.py](../../backends/bloodshot-core/verify.py). The transform math
lives in the [adapter](../../backends/bloodshot-core/base_uv.blood).

Run `examples/assets/texture.sh --transform` with the Linux
[sampling dependencies](../../packages/assets/TEXTURES.md#reproduce-the-sampling-check).
This option uses [pinned inputs](transform/samples.sha256) from MultiUVTest
(credited below) and Khronos [TextureTransformTest](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/TextureTransformTest),
© 2018 Microsoft, [CC0](https://creativecommons.org/publicdomain/zero/1.0/).
The example uses local copies in `target/assets/uv` or downloads those
fixed paths and verifies their hashes. Pillow decodes the two source PNGs
once offline. The native and WASM [client](transform/quad.blood) independently
imports each quad, checks the material and image reference and expands the
indices into a uniform buffer. Both render through the same
[shader](transform/quad.wgsl). The capture in `target/transform.png`
shows the six base quads in isolation, omitting the sample's marker overlays.

On native wgpu and Chromium WebGPU with SwiftShader, the six 128×128
linear RGBA8 outputs matched each other exactly and differed from the
[independent reference](transform/check.py) by at most one byte per channel.
The test allows two bytes and checks expanded geometry within 0.000002.
The separate `examples/assets/run.sh` check uses temporary BoxTextured
GLB variants with shared geometry, identity and mirrored material mappings
and prepared material lookup.

## Prepared texture channels

After `assets.prepare_glb` or `assets.prepare_gltf`, use
[`file.texture_channel(mesh,part,kind)`](../../backends/bloodshot-core/channels.blood)
to resolve one primitive and channel. A missing texture returns `.None`.
Invalid selections, missing requested coordinates and malformed bindings fail.
This query takes a **mesh index**, unlike the node-based material lookup.

```blood
if file.texture_channel(0,0,.Emissive)? is .Some(map) {
    let mesh = file.mesh(0,0)?
    assert map.uvs.len()==mesh.positions.len()
    // Use map.uvs with mesh.indices. The transform is already applied.
}
```

Each result records the material and texture indices, image range or
external reference, wrap modes, effective `coord_set`, affine `transform`
and a new UV stream in top-first coordinates. Read embedded pixels from
`file.image_bytes(range)?` and decode the encoded file separately.
The caller owns URI authorization, filtering and shading. Use only the
factors associated with the requested slot.

| Slot | Interpretation | Factors |
| --- | --- | --- |
| BaseColor | sRGB RGB and linear alpha | `base`, linear RGBA |
| Emissive | sRGB RGB | `emissive`, linear RGB, default black, times `emissive_strength` (default 1) |
| MetallicRoughness | linear G roughness and B metallic | `roughness`, `metallic` |
| Normal | linear tangent-space XYZ | `normal_scale` on XY before normalization |
| Occlusion | linear R | `strength` interpolates from one to sampled R |

UV0 and UV1 support float32 and normalized unsigned byte or short VEC2
accessors. Optional KHR_texture_transform selects its own set when present
and overrides the slot's `texCoord`. UV2 and above and required extensions
are rejected. UV baking does not modify the source mesh, skin, morph or
tangent streams. Regeneration is a separate opt-in step. A normal mapped draw
needs a basis appropriate to its actual UVs, especially with rotation,
mirroring or an alternate set. The channel query does not implement
extension shading, material animation, blending or a PBR renderer.

The `--transform` check also draws the first indexed face of
[MultiUVTest](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/MultiUVTest)
as separate base-color UV0 and emissive UV1 contributions. Model © 2017
Hilo 3D, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The glTF logo is subject to the
[Khronos trademark terms](https://github.com/KhronosGroup/glTF-Sample-Assets/blob/6927e3f720516e33929f0361d564a2c075f4b3d2/LICENSES/LicenseRef-LegalMark-Khronos.txt).
Both offscreen 128×128 readbacks matched across native and Chromium
SwiftShader. Maximum error against CPU triangle interpolation and
bilinear sRGB decoding was one byte per channel. The saved six-quad
capture remains limited to TextureTransformTest. The separate `run.sh`
check uses synthetic channel bindings on BoxTextured for normalized
UV1, mirrored and overridden mappings, scalar factors, missing textures
and malformed slots. It does not shade the data textures.

## Regenerating normal-map tangents

Use the [Blood cooker](../../packages/assets/tangents.blood) when a
primitive lacks authored tangents or a changed UV mapping needs a new
basis. Supply the **final normal texture** coordinates, in glTF's top-first
convention. The prepared channel has already applied the UV selection and
transform. Do not flip V again.

```blood
let mesh = file.mesh(0,0)?
if file.texture_channel(0,0,.Normal)? is .Some(map) {
    let frames = assets.corner_tangents(mesh,map.uvs.view_of(),.Reject)?
    assert frames.values.len()==mesh.indices.len()
}
```

Each result is a float4 per triangle corner. Reconstruct the bitangent as
`cross(normal,tangent.xyz)*tangent.w` after orthonormalization. Source
index `mesh.indices[i]` still addresses positions, normals, skin influences
and morph deltas for corner `i`. Keep this correspondence when expanding
vertices or splitting seams. The function leaves all input streams intact.
It does not retarget authored tangent deltas to a new basis or run skinning.
For changing surfaces, regenerate using the corresponding deformed geometry
or supply a consistent transformed tangent stream.

The cooker uses Bloodshot V3 operations to project each face's increasing-U
direction onto the vertex tangent plane. Projected corner angles weight
these unit vectors separately for each source index and handedness.
Opposite orientations can share an input vertex without canceling each
other. Split disconnected fans and hard seams in the input. This indexed
algorithm does not perform general welding, topology grouping or quad
processing. Budget two V3 accumulators per source vertex, a float4 per
corner and optional face IDs. Vertices and corners are each limited to
16,777,216. This is an allocating cook step.

* `.Reject` fails on singular or numerically collapsed UV triangles.
* `.Axis` chooses a deterministic perpendicular tangent with positive
  handedness for those corners and lists their zero-based triangle IDs in
  `fallback_faces`. This makes the missing direction explicit. A fallback
  cannot recover normal-map detail on a collapsed parameterization.
* Invalid indices, unusable normals, collapsed geometry, nonfinite input
  at referenced corners and undefined tangent directions fail both policies.

### Reference and render check

Run `examples/assets/texture.sh --tangent` with the Linux
[sampling dependencies](../../packages/assets/TEXTURES.md#reproduce-the-sampling-check).
The [runner](tangent/run.sh) uses local files in `target/assets/tangent`
or downloads the five [hash-pinned inputs](tangent/samples.sha256).
It also accepts the existing normal PNG in `target/assets`. The C
[reference adapter](tangent/reference.c) compiles unmodified
[MikkTSpace](https://github.com/mmikk/MikkTSpace/tree/3e895b49d05ea07e4c2133156cfa94369e19e409)
by Morten S. Mikkelsen, © 2011, zlib license, for the test only.
The SDK and WASM client require no C reference dependency.

The [Khronos NormalTangentTest](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/NormalTangentTest)
by Ed Mackey, © 2018 Analytical Graphics, Inc., [CC0](https://creativecommons.org/publicdomain/zero/1.0/),
has 3,983 vertices and 7,774 triangles without an authored TANGENT.
The test compares all 23,322 corners with MikkTSpace for the original
and a temporary U reflection followed by a 0.35-radian rotation and offset.
Every sign matched. The maximum tangent vector distance was below 2.3e-7.
This fixture does not establish general MikkTSpace equivalence.

![Object normals with original UVs on the left and transformed UVs on the right](tangent/frames.png)

The [shader](tangent/frames.wgsl) shows object-space normals from the
linear normal texture with repeat sampling at level zero. It uses no
lighting. On SwiftShader, native wgpu and Chromium WebGPU produced
identical 384×384 RGBA8 results for each mapping. Native frames using
the reference tangents matched exactly too. The check allows 1e-5
vector error and two byte values per channel. The combined capture is
written to `target/tangents.png`. Hardware GPU behavior is unverified.

## Shading imported material ranges

Run `examples/assets/texture.sh --paint` with the Linux
[sampling prerequisites](../../packages/assets/TEXTURES.md#reproduce-the-sampling-check)
and a Clang supporting C23 `#embed`. The [runner](paint/run.sh) uses
[hash-pinned files](paint/samples.sha256) from `target/assets/tangent`
or downloads them from the fixed Khronos revision. It also accepts
`target/assets/NormalTangentTest_Normal.png`. No model-supplied path is
opened. The SDK import functions do no I/O.

![Original and split materials above, zero and sixfold emission below](paint/materials.png)

The upper left panel uses the maps from [NormalTangentTest](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/NormalTangentTest)
by Ed Mackey, © 2018 Analytical Graphics, Inc., CC0. For the upper right panel
the test temporarily partitions triangles by X coordinate into two
primitives sharing the same vertex accessors. The second material changes
the base, metallic and roughness factors, uses reduced normal detail
(0.55) at twice the UV frequency and reuses the base image for emission.
The bottom panels change only the second material’s emission gain to 0 and 6.
All four captures use the same camera, ambient and directional light with
shadows off. Output is written to `target/materials.png`.

Optional `KHR_materials_emissive_strength` uses the pinned Bloodshot
`gltf3d.blood` extension schema. Both `CoreFactors` and the emissive
`ChannelMap` retain the unscaled factor and a finite nonnegative gain.
Pass `f.linear_emission()` once to the renderer, including for materials
without an emission map. Values above one survive until display mapping.
The public renderer accepts components up to 65504. Required extensions
remain unsupported.

The native and WASM tests also inspect both materials in
[CompareEmissiveStrength](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/CompareEmissiveStrength)
by Eric Chadwick and DGG, © 2024, CC0. They verify unit factors and gains
of 1 and 3. The glTF logo © 2017 Khronos Group is subject to
[trademark terms](https://github.com/KhronosGroup/glTF-Sample-Assets/blob/6927e3f720516e33929f0361d564a2c075f4b3d2/LICENSES/LicenseRef-LegalMark-Khronos.txt).
The runner reads metadata only for this sample and does not render the logo.

1. Read `file.core_factors(mesh,part)?` for linear multipliers even when
   textures are absent, plus alpha mode, double-sided and occlusion flags.
   This query omits alpha cutoff. Load each needed texture with
   `file.texture_channel(mesh,part,kind)?` and validate its binding.
2. The [Blood client](paint/paint.blood) regenerates corner tangents
   against the final normal UVs, packs the common UVs to two 15-bit
   fields and emits a `gfx.MaterialRange` per primitive. It submits a
   [material frame](../../packages/gfx/surface.blood) of 208 or 256
   bytes. The public frame path uses one identity joint and a zero
   morph target to draw this static mesh.
3. [Native](paint/draw.c) and [browser](paint/paint.js) use the existing
   [lit renderer](../rig-view/MATERIALS.md) and its shared GGX shader.
   The base and emission maps use sRGB decoding. Metallic uses B and
   roughness G of the linear packed texture. Normal detail is linear.

**Occlusion is omitted by explicit application choice.** The current
renderer has no independent AO input. The example rejects the source
unless the caller opts in to omission. It still validates the slot and
strength. Inverting only the packed red channel must leave the native
render unchanged. The adapter covers opaque, two-sided sample geometry
and the pinned shared texture set with a linear repeat sampler at LOD
zero. Only positive uniform normal UV repeat fits this example. Offset,
rotation, anisotropic repeat, separate UV sets, alpha masking and blending
are rejected. The renderer uses its own lighting and display transform.
This is a fixture integration, with no general glTF PBR conformance claim.

The [CPU check](paint/reference.py) projects original indexed geometry,
finds visible interior samples, interpolates perspective-correct attributes,
filters the source maps and independently evaluates Smith GGX, Schlick
Fresnel, diffuse, ambient, emission and output encoding. It takes the
cooked tangents as input, separately checked by `--tangent`. On native
SwiftShader, maximum RGB byte error was 2 at 184 original samples and 1
at each of the three sets of 184 split samples (98 and 86 per material).
The test allows maximum 4 and mean below 0.5 per range. All four Chromium
SwiftShader 384×384 RGB captures and material packets matched native
exactly. Physical GPUs were not tested.

A separate CPU comparison multiplies only ambient light by
`1 + strength * (packed.r - 1)`, holding direct light and emission fixed.
For the original sample it changed 265 of 552 RGB values by up to 7
bytes on the 0–255 scale. This measures the effect of omitting AO.
It does not establish GPU support for AO.
