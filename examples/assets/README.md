# Static scene and material inspection

For an independent installed SDK client that imports skinned GLB materials, selectively loads resources and samples clips in native and Chromium builds, see the [import guide](import/README.md).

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
| Prepared texture channels | UV0 and UV1, optional per-slot transform and factors | Five core texture slots, [lit example](#shading-imported-material-ranges) uses packed AO |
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

**AO shares the metallic-roughness texture, UVs and sampler.** The
[optional repack step](../../packages/assets/TEXTURES.md#packed-ambient-occlusion)
handles independent AO flips and whole-texel shifts on repeat maps.
Different UV sets and fractional shifts fail explicitly.

Run `examples/assets/texture.sh --paint` with the Linux
[sampling prerequisites](../../packages/assets/TEXTURES.md#reproduce-the-sampling-check)
and a Clang supporting C23 `#embed`. The [runner](paint/run.sh) uses
[hash-pinned files](paint/samples.sha256) from `target/assets/tangent`
or downloads them from the fixed Khronos revision. It also accepts
`target/assets/NormalTangentTest_Normal.png`. No model-supplied path is
opened. The SDK import functions do no I/O.

![Original and split materials, emission changes, AO transforms and rear views](paint/materials.png)

The upper left panel uses the maps from [NormalTangentTest](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/NormalTangentTest)
by Ed Mackey, © 2018 Analytical Graphics, Inc., CC0. For the upper right panel
the test temporarily partitions triangles by X coordinate into two
primitives sharing the same vertex accessors. The second material changes
the base, metallic and roughness factors, halves AO strength, uses reduced normal detail
(0.55) at twice the UV frequency and reuses the base image for emission.
The second row changes only the second material’s emission gain to 0 and 6.
The third row uses the original mesh and textures with a test-authored
`KHR_texture_transform` on AO alone. The left lookup shifts by (+512, −256)
texels and the right flips both axes. Both variants use a separate output
buffer and a single primitive. The native runner checks all 2048×2048
texels against NumPy permutations and compares the WASM bytes exactly.
The last row turns positions and normals 180 degrees around Y. Left
shows the original double-sided material. Right uses the two-material
split with the second primitive made single-sided. Its back faces now
reveal the background. All eight captures use the same camera, ambient and directional light with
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
   For MASK, `alpha_cutoff` defaults to 0.5. Load each needed texture with
   `file.texture_channel(mesh,part,kind)?` and validate its binding.
2. The [Blood client](paint/paint.blood) regenerates corner tangents
   against the final normal UVs, packs the common UVs to two 15-bit
   fields and emits a `gfx.MaterialRange` per primitive. It submits a
   [material frame](../../packages/gfx/surface.blood) of 208 or 256
   bytes. The public frame path uses one identity joint and a zero
   morph target to draw this static mesh.
3. [Native](native/lit.blood) and [browser](paint/paint.js) use the existing
   [lit renderer](../rig-view/MATERIALS.md) and its shared GGX shader.
   The base and emission maps use sRGB decoding. Metallic uses B and
   roughness G of the linear packed texture. Normal detail is linear.

The adapter reads linear red from the shared ORM map for ambient
occlusion. It validates that the AO slot uses the same image, effective
UVs and addressing as metallic-roughness. Missing AO maps set strength
to zero. An authored map defaults to full strength. The caller can also
explicitly omit AO. The [renderer](../rig-view/MATERIALS.md) quantizes
strength to 8 bits in the style field of each 48-byte row.

The adapter covers opaque, single- and double-sided sample geometry
and the pinned shared texture set with a linear repeat sampler at LOD
zero. Only positive uniform normal UV repeat fits this example. Normal offset,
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
For shifted and flipped AO the CPU sampled the original red channel at
transformed coordinates. Maximum errors were 1 and 2 across 184 probes each.
The test allows maximum 4 and mean below 0.5 per range. All eight Chromium
SwiftShader 384×384 RGB captures and material packets matched native
exactly. Physical GPUs were not tested.

The CPU reference uses full-precision glTF strength and multiplies
only ambient light by `1 + strength * (packed.r - 1)`. Compared with AO
disabled, the original CPU sample changed 265 of 552 RGB values by up to
7 levels on the 0–255 scale. In the split native render, enabling AO
changed 64,094 channels by up to 9 levels across the full frame.
Inverting red with ambient set to zero left the render byte-identical.
With constant metallic and roughness and ambient restored, red still
modulated the image. An absent AO map, zero strength and explicit omission
produced identical native output.

### Opaque front and back faces

Use [assets.opaque_faces](../../packages/assets/sides.blood) per primitive
with counterclockwise front faces and back-face culling (`LitBack` or
`cull: "back"`). It returns a plan without allocating mesh storage.

```blood
let faces = assets.opaque_faces(factors,mesh.indices.len())?
for i in 0..faces.corners {
    let face = faces.corner(i)?
    let k = mesh.indices[face.source].to_u64()
    let normal = face.normal(mesh.normals[k])
    let tangent = face.tangent(frames.values[face.source])
    // Emit mesh.positions[k], UVs at k, normal and tangent.
}
```

Use `faces.corners` for the material range length. Single-sided ranges
keep their original indices. Double-sided ranges append each triangle
with its last two corners exchanged. The back copy negates N, T and
handedness so the bitangent and final mapped normal also reverse. UVs,
position and any other vertex attributes still use the source index.
The lit shader receives ordinary front-facing triangles. Turning off
culling alone leaves imported normals facing their original direction.

This approach doubles corner storage and vertex processing for the
double-sided ranges in this example, from 23,322 to 46,644 corners for
the original material. Prefer a shader with a facing input if that cost
is unacceptable. This example uses static meshes and orientation-preserving
transforms. Reflections require separate winding and tangent corrections.

The CPU reference determines facing from projected winding and reverses
the final perturbed normal. The all-double-sided rear view had 193
interior probes (187 rear-facing) with maximum error 3 RGB levels.
In the mixed view, 1,693 double-sided probes and 55 surviving single-sided
probes had maximum errors 2 and 4. The check also confirmed 2,030 background
pixels behind culled triangles, excluding samples within 1/16 pixel of a
visible edge for rasterization precision. The first six captures were
byte-identical to the previous two-sided draw without culling.

**Opacity limits.** The opaque adapter rejects MASK and BLEND. Lit surfaces
write opaque depth. The separate glow pass blends sprites and cannot
supply material alpha coverage or glTF transparency ordering. Cutouts
need a matching discard rule in color and shadow passes. Transparent
overlap needs a separate compositing strategy, since primitive submission
order alone cannot correctly sort intersecting surfaces.

## Directional alpha cutouts

Run `examples/assets/texture.sh --cutout` with the same prerequisites
as [the paint example](#shading-imported-material-ranges). The runner
uses [hash-pinned inputs](mask/samples.sha256) from `target/assets/mask`
or the fixed Khronos URLs. It writes `target/cutout.png`.

![Red cutout card with blue sunlight and moving green spotlight shadows](mask/cutout.png)

The upper six views show directional light alone. The lower six add a
moving green spotlight. The [Blood example](mask/material.blood) reads the MASK material of mesh 2
and resolves the exact base texture of
[CompareAlphaCoverage](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/CompareAlphaCoverage)
by Eric Chadwick and DGG, © 2024 Public, CC0. The model's glTF logo
© 2017 Khronos Group is subject to
[trademark terms](https://github.com/KhronosGroup/glTF-Sample-Assets/blob/6927e3f720516e33929f0361d564a2c075f4b3d2/LICENSES/LicenseRef-LegalMark-Khronos.txt).
Only the fur base texture is used. The diagnostic geometry and red/blue
lighting isolate coverage and depth rather than reproduce the model scene.
A red card draws first. The blue receiver behind it draws second.
Discarded fragments must reveal the wall and let sunlight through.

| Left | Right |
| --- | --- |
| Authored cutoff 0.2, 24,077 passing pixels | Opaque control, 36,864 |
| Missing cutoff defaults to 0.5, 20,950 | Base alpha factor 0.35 at cutoff 0.2, 20,235 |
| Cutoff 1.1, zero | Explicit 128² box-filtered level at 0.2, 26,118 |

[CPU checks](mask/check.py) independently project all twelve 512×256 images,
compare every directional pass/fail decision and invert each of nine shadow-filter
taps onto the card. A fractional light focus avoids ambiguous nearest
sample boundaries. On SwiftShader the receiver's blue channel matched
the reference exactly, including 8,350 shadowed pixels in the authored
case. Chromium matched native RGB and WASM matched native packets byte
for byte. The authored case includes 41 samples exactly at the threshold.
The 128² control illustrates coverage drift from averaging alpha. It
uses a diagnostic byte average and manual level selection. For separate
coverage-preserving mip tests run `examples/assets/texture.sh --sample`.
Physical GPUs and automatic mip selection were not tested.

For the lower six views, read left to right in groups of three. Each
group uses three spotlight positions, first with the 1024² source then
with the 128² level. The emitter points down −Z. Its 4:1 cone radius to
depth ratio spans eight source texels per shadow texel at the card.
The test uses translations of 320 and 512 source texels and offsets
the initial center to avoid nearest-filter ties. These positions test
repeatable sampling. Arbitrary subtexel motion can still shimmer.

The CPU reference projects each receiver sample into the perspective
tile and traces nine shadow taps back onto the card. It evaluates cone
falloff, distance attenuation, stepped diffuse lighting and display
encoding independently. Each position had 24,410 visible receiver pixels
with some spotlight shadow at 1024² and 23,797 at 128². Maximum green
error was one level. The directional blue channel stayed byte-identical.
Both adapters rejected spot packets before target migration. After the
rebuild they replayed the first spotlight position and returned to the
directional frame without changing a pixel.

Route MASK through [gfx.cutout_frame](../../packages/gfx/cutout.blood)
with `factor=f.base[3]` and `cutoff=f.alpha_cutoff`. Use a zero cutoff for
opaque ranges. The [lit adapter contract](../rig-view/MATERIALS.md#directional-cutouts)
describes the required host options. BLEND is rejected. Discard writes
no depth, while passing pixels write opaque depth. This provides no
partial transparency, sorting or order-independent compositing. The
card is front-facing and static. Reflected winding and per-vertex color
alpha require separate preparation.

## Caller-ordered transparent base color

Run `examples/assets/texture.sh --blend` with the cutout prerequisites
above. The [example](blend/plan.blood) uses the same pinned CC0 fur texture
and CompareAlphaCoverage material modes from meshes 0, 2 and 5. It copies
the blended primitive for a second layer, changes tint factors and draws
screen-aligned cards with nearest sampling. Output goes to `target/blend.png`.

![Straight and premultiplied rows with opposite layer orders](blend/blend.png)

Call [assets.alpha_order](../../packages/assets/order.blood) once per view
with a mode per draw occurrence and the desired sequence of BLEND indices.
Provide separate scratch and output arrays with one byte and one u32 per
draw respectively. The returned length splits the stable OPAQUE/MASK prefix
from the supplied BLEND suffix. Missing, repeated, solid or out-of-range
indices return None and leave output unchanged. The caller determines
back-to-front order. The right column deliberately reverses it.

1. Render solid draws into linear RGBA8 and store Depth32Float. OPAQUE
   ignores alpha. MASK discards below the authored cutoff and writes
   opaque color and depth elsewhere.
2. Load the color attachment in a second pass. Read the stored depth
   texture at each pixel and discard fragments at or behind solid depth.
   No depth attachment is writable. Both rows decode sRGB before blending.
   The top uses straight shader output with source factor src-alpha. The
   bottom multiplies linear RGB by alpha once and uses source factor one.
   Both accumulate source-over alpha and attenuate destination RGBA by
   one minus source alpha. The target holds premultiplied color.
3. Compare raw bytes before displaying over a checkerboard. The independent
   [CPU reference](blend/check.py) evaluates all four 256×256 frames.
   Native wgpu and Chromium on SwiftShader agreed byte for byte, as did
   both input conventions. Maximum CPU difference was one channel level.
   Reversing the two layers changed 9,325 pixels.

### Blending lit materials

The same command also writes `target/lit-blend.png`. Both passes now use
[paint_linear](../../backends/gfx-web/lit.wgsl), the shared directional
GGX, ambient and emission calculation used by the opaque material renderer.
The [card shader](blend/card.wgsl) supplies a front-facing normal,
orthographic eye and one unshadowed sun. RGB lighting leaves coverage
unchanged. Premultiplication happens **after** shading, so specular and
emission fade with the surface. The checkerboard and display encoding still
come last.

![Lit fur cards with reversed order on the right](blend/lit-blend.png)

The factor-only lit fixture keeps the fur base texture and alpha modes. It explicitly
removes the remaining maps from the source JSON and authors distinct
metallic, roughness and emissive factors before glTF import. That variant
rejects normal, metallic-roughness, emissive and occlusion textures, along
with nonidentity base UV transforms. The unlit option remains available
for base color alone. Both paths use the example's nearest sampling policy.

Across the four lit frames, native and Chromium SwiftShader agreed exactly.
The independent CPU lighting and source-over reference differed by at most
one byte per channel. Reversing order changed 9,385 pixels. The reference
checks that this fixture's radiance fits linear RGBA8. Brighter HDR scenes
need a higher range target to avoid clipping before blending.

### Packed channels on transparent panels

The third capture, `target/mapped-blend.png`, uses all four CC0 fur maps
from CompareAlphaCoverage. For offline runs, put `FurNormal.png`,
`FurORM.jpg` and `FurEmissive.jpg` alongside the three cutout files in
`target/assets/mask/`. The runner checks the [additional hashes](blend/textures.sha256)
before decoding. Only the test runner fetches missing files.

![Mapped fur with caller-controlled layer order](blend/mapped-blend.png)

The mapped variant keeps the source channel references, modifies base tints
and varies material factors on the second transparent layer. It requires
identity UV0 and repeat addressing on all channels, with the same texture
index for metallic-roughness and occlusion. Tests reject a changed UV set,
a mismatched AO image and an independent emissive offset.

A single 2048² RGBA8 atlas (16 MiB) fits the command binding budget. Base,
ORM and tangent-space normal each occupy a 1024² tile. Emission occupies
512² in the last tile. Integer level-zero loads avoid boundary filtering.
Hardware filtering across the complete atlas would leak between tiles.

* Decode sRGB only on base and emissive RGB. Keep coverage linear.
* Apply ORM red to ambient using occlusion strength. Multiply roughness by
  green and metallic by blue. Apply emission before alpha multiplication.
* Scale tangent-space XY and normalize. The front-facing cards have U right
  and V down, so the bitangent is negative Y. The angled light tests both axes.

The independent reference samples the original images directly. It checks
each pixel against GGX lighting, stored depth and ordered source-over.
The nearest-sampled lit runs also compare native alpha bytes with the unlit capture.
The four mapped frames matched byte for byte across the CPU reference,
native wgpu and Chromium SwiftShader. Reversing the two blended draws
changed 9,091 pixels.

### Isolated bilinear mip sampling

The same `--blend` run writes `target/filtered-3.png` and
`target/filtered-4.png`. Each shows both layer orders and both input
alpha conventions. The transparent panels project to 192² and 96² pixels.

| Level 3 | Level 4 |
| --- | --- |
| ![Filtered full-size panels](blend/filtered-3.png) | ![Filtered half-size panels](blend/filtered-4.png) |

The [offline test cooker](blend/filtering.py) calls Blood's `assets.tile_mips`
through `sample_tile` once per tile. It packs levels 0–4 into a single
RGBA8 chain, filling unused space with magenta. Normal mips average unit
vectors and renormalize. The test checks each reduced vector's length
within 0.007 and verifies the rounded arithmetic mean of every alpha block.
ORM is opaque linear data. Color mips average premultiplied linear light
and store straight sRGB plus linear alpha.

The example chooses the level explicitly. Emission uses one level finer
because its base image has half the resolution. The shader wraps each
integer tap inside its power-of-two tile **before** adding the level's
atlas origin. It decodes and premultiplies color taps before bilinear
interpolation, then recovers straight RGB for shading. The final normal
is normalized after filtering and scale. There is no trilinear or
anisotropic filtering, automatic LOD selection or cutout coverage rescaling.

The CPU reference uses the same cooked planes but indexes each separately.
The first row and column sample across the repeat seam. Native and Chromium
SwiftShader matched across eight frames with maximum CPU error of one
channel level. Reversing order changed 12,553 and 3,189 pixels respectively.
A pilot placing the first sample exactly at UV zero exposed float rounding
around the 0.2 MASK threshold, changing depth at a few pixels. Both tests
now sample 1/16 pixel inside the boundary and check the cutoff margin.
Exact threshold ties can still vary across implementations.

This single-sample example uses public graphics commands. It provides no
transparent shadows, automatic sorting or intersecting surface solution.
The standard lit adapter still rejects BLEND. Its display-encoded output
and discarded depth cannot be used directly for this linear pass.

## Sources and validation

[Bloodshot](../../vendor/bloodshot/LICENSE), MIT, copyright 2026 Anomaly,
pin 9cd73ba4589f3d5d78c5d4eebfe2b875b3bdcc96. The verifier checks
`src/geometry/io/gltf3d.blood` placement, RGB, tint, sampler, image and
external buffer code and `src/scene/scene3d.blood` wrap modes. The adapter
returns metadata without allocating a renderer geometry bank.

Khronos glTF-Sample-Assets commit 6927e3f720516e33929f0361d564a2c075f4b3d2,
[hashes](samples.sha256). [BoxTextured](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/BoxTextured)
© 2017 Cesium, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The Cesium logo is subject to the linked sample's trademark terms.
[BoxVertexColors](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/BoxVertexColors)
by Marco Hutter, 2023, [CC0](https://creativecommons.org/publicdomain/zero/1.0/).
[variants.py](variants.py) locally changes placement, material, color,
buffer and error cases for testing. No pixels are displayed or modified.

## Sparse positions

`load_glb` and `load_external_mesh` accept sparse POSITION overrides on
a float32 VEC3 accessor with a dense or implicit zero base. Indices are tightly packed unsigned
8-, 16- or 32-bit integers in strictly increasing order. The reader checks
bounds, alignment and finite values and reconstructs missing normals after
patching, using the pinned Bloodshot normal loop. Only decoded positions
are modified. Source bytes and other accessors remain unchanged. Without a bufferView,
positions initially contain zeros. Expansion is capped at 1,048,576
vertices for this case. The verifier applies three explicit substitutions
to the pinned glTF excerpt for the omitted view, stream parameter and zero
position read. It verifies all remaining extracted bytes. For sparse normals,
skin attributes or morph data, use the optional preparation API below.

[SimpleSparseAccessor](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/SimpleSparseAccessor)
by Marco Hutter, 2017, from the same pinned collection. Its legal section
lists [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The test checks the three displaced positions in the original JSON and
binary, generates GLBs with each index width and rejects fifteen malformed
patches. All conversions stay in the temporary directory.

## Animated import matrix

Run `examples/assets/rigs.sh` for the native checks. Add `--web` to compare
native positions and normals with the two [WebGPU compute paths](../skin/parity.wgsl).
This option uses the Chromium and Python setup from the [skin example](../skin/README.md).
The test checks sample hashes before parsing and deletes temporary pose records
on exit. The browser receives only records and shader code through intercepted
routes. It draws the retargeted RiggedFigure with a solid test color, compares
screenshots and releases the targets. Supply pinned GLBs in `target/assets`
or pass `--fetch` to allow missing test files to be downloaded into the
temporary workspace for this run only.

| Pinned GLB | Selected nodes | Mesh vertices | Nodes / joints per selected skin | Checked motion |
| --- | --- | ---: | ---: | --- |
| CesiumMan | 2 | 3,273 | 22 / 19 | Clip 0, right leg IK, retarget source |
| RiggedFigure | 1 | 370 | 22 / 19 | Clip 0, right leg IK, retarget destination |
| Fox | 1 | 1,728 | 26 / 24 | Survey, Walk, Run, left leg IK, generated normals |
| RecursiveSkeletons | 10 and 923 | 40 each | 924 / 10 | 840 tracks, first and last of 84 skins |

### Companion deformation checks

The optional [morph harness](../animation/morph/README.md) uses a separate
[hash list](../animation/morph/samples.sha256) with source and license links
in its README. Run `examples/animation/morph.sh` with the two original GLBs.
Derived bindings and buffer layouts are created locally for the test.

| Source | Selection | Verified output | Limits |
| --- | --- | --- | --- |
| AnimatedMorphCube | Node 0, primitive 0, clip 0 | Two LINEAR targets, 24 positions, normals and tangent deltas, three indexed views | Compute reference uses WASM weights |
| AnimatedMorphCube derivative | Added one-joint binding, 72 clip times | Morph before rotation, dense and sparse GLB, two-buffer glTF, three native BMAS snapshots restored in WASM | Static pose cache and separate MRP1 animated companion |
| MorphPrimitivesTest | Node 1, primitives 0 and 1 | Default 0.5 weight, 21 and 9 vertices, two base colors, embedded JPEG payload | No texture sampling check in this harness |
| CesiumMan, RiggedFigure and Fox | Five clips in the [inspector](../animation/inspector/) | GLB and one external buffer, 61 samples per clip, event editing and export | Skeleton projection, two sources and one weight |

### Skeletal benchmark

[Native code](rigs/main.blood) uses eight explicit phases per case. It
checks for actual vertex motion and zero heap allocations during sampling,
retargeting and solves. Loading and preparing comparison records allocate.
The biped transfer uses separate unanimated rest loads, 19 explicit node
correspondences, verified matrix-root axes and a synchronized crossfade.
It queries application markers at zero and half duration, accumulates the
source torso displacement below its static parent, and checks the mapped
translation in the destination parent frame. The first and last sampled
poses changed 22,867 pixels at 512 × 512 with exact replay in Chromium
156 SwiftShader. This draw uses native CPU-skinned vertices. Separate
compute checks exercise both GPU palette layouts.
The IK check reconstructs a sampled ankle from measured link lengths and
a supplied pole. It checks reach, without replacing the clip's joint pose.
This tests pose arithmetic, without establishing visual quality or automatic
retargeting. The recursive file exercises a large hierarchy with small
meshes. It does not exercise simultaneous drawing of all 84 skins.

For both 48- and 64-byte palette strides, Chromium 156 SwiftShader matched
native positions exactly across the eight cases. The largest normal error
was 2.3842e-7. The component threshold is 1e-5. This is software compute
evidence. No hardware performance measurement is included.

All four files come from the same pinned Khronos collection
([hashes](rigs/samples.sha256)). Attribution follows the linked sample
READMEs. All pose and palette conversions are local test data.

* [CesiumMan](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/CesiumMan)
  and [RiggedFigure](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/RiggedFigure)
  © 2017 Cesium, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  The Cesium logo retains the sample's trademark terms.
* [Fox](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/Fox)
  model by PixelMannen (2014, CC0), rig and animation by tomkranis
  (2014, CC BY 4.0), glTF conversion by AsoboStudio and scurest
  (2017, CC BY 4.0).
* [RecursiveSkeletons](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/RecursiveSkeletons)
  © 2021 SharpGLTF, Vicente Penades, CC BY 4.0. Its legal metadata also
  credits Cesium (2017, CC BY 4.0).

## Texture cooking

See [the offline texture adapter](../../packages/assets/TEXTURES.md)
for PNG and JPEG decode, BMAS v1 artifacts, typed dependency manifests,
and native and WASM verification. The cooker operates on supplied bytes
or a local file and never fetches the samples.

### External animated skins

`assets.load_external_skin(json,uri,bin,node,part,clip)` reads one skin
from caller-supplied bytes. Provide the exact buffer URI from the glTF
document and its content. The application chooses how to resolve and
limit that reference. The loader performs no file or network I/O and
uses the declared buffer length, even when the supplied slice is larger.
The result owns its mesh, binds and optional animation tracks.

Run `examples/animation/inspector.sh` with its three pinned GLBs to compare
their original and split representations. The [fixture splitter](../animation/inspector/split.py)
only handles these already verified files. The test checks 61 world-space
skeleton samples from each of five clips on native and WASM targets.
It also submits truncated JSON, mismatched URIs and short buffers to
the native loader. Texture resolution is separate. This does not cover
multiple buffers, sparse skin attributes or morph channels.

### Preparing sparse and multi-buffer inputs

Use `assets.prepare_glb(data,binary_budget)` or
`assets.prepare_gltf(json,ranges,bytes,binary_budget)` before selecting
primitives. Each `bloodshot.BufferRange { uri, start, length }` maps an exact
URI to a caller-authorized slice of the input byte array. Ranges may appear
in any order. No file or network resolution occurs. Each declared URI must
match exactly one supplied range. Trailing bytes past the declared length
are ignored. Views are checked against their own buffer before concatenation.

The owned result supports `mesh(mesh,part)`, `skin(node,part,clip)`,
`morph(node,part,clip)` and `morph_skin(node,part,clip)`. A call to
`material(node,part)` describes the primitive with identity placement.
Use `image_bytes(range)` on the same prepared asset for embedded content.
Each selection decodes its owned result. Keep these results for playback.

The binary budget includes alignment and all expanded sparse rows. It
excludes JSON metadata, temporary allocations, decoded meshes and caller
storage. Limit source bytes separately. This path accepts up to 256 buffers
and 1 GiB resolved binary, with at most 1,048,576 elements per sparse
accessor. Supported expansion layouts are float32 scalar, VEC3, VEC4 and
unsigned byte or short VEC4. The selected loader still checks its attribute
semantics. Sparse index streams must be strictly increasing and in range.
Both implicit zero bases and existing vertex data are supported. Each
accessor receives an independent packed view. Original input stays intact.
