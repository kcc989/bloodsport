# Static scene and material inspection

Run `examples/assets/run.sh` after bootstrap with Blood 0.0.25, Python 3,
curl and sha256sum. This optional native check stages just the assets
package and Bloodshot. It downloads three public samples to temporary storage,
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

Scope is static TRIANGLES with one buffer and optional embedded base
texture on TEXCOORD_0. No external images, required
extensions, full material shading, filter settings or alpha mode handling.
Use the separate skin loader for animated nodes. Budget trusted inputs
before parsing.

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
position read. It verifies all remaining extracted bytes. Sparse normals,
sparse skin data and other sparse attributes remain unsupported.

[SimpleSparseAccessor](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/SimpleSparseAccessor)
by Marco Hutter, 2017, from the same pinned collection. Its legal section
lists [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The test checks the three displaced positions in the original JSON and
binary, generates GLBs with each index width and rejects fifteen malformed
patches. All conversions stay in the temporary directory.
