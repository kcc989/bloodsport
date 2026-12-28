# Offline mesh and clip import

From a checkout with Python 3 and Blood 0.0.25, run the following commands
to generate the original 10,280-vertex example and cook its first skin.
The destination must be new. The tool reads a local, trusted GLB. It
performs no downloads.

```sh
mkdir -p target
python3 examples/skin/fixture.py target/coil.glb
python3 examples/assets/cook.py target/coil.glb target/coil --node 0 --part 0 --clip 0
```

Select a skinned **mesh node** by its glTF index. Part defaults to zero.
Omit `--clip` to retain the rest pose without animation tracks.
The host stages a small independent assets workspace. [Blood](cooker/main.blood)
performs the import, writes both files and verifies them before publication.
The same APIs work without the Python host.

* `mesh.bmas` uses Bloodshot's BMAS v1 mesh (eight float32 values per
  vertex and uint32 triangle indices). It can be shared between clips.
  `assets.cook_mesh` and `assets.load_mesh` work independently. UVs
  retain the importer convention. Flip V as appropriate for the backend.
* `clip.bmas` uses BMAS v1 Blob with CLP1 payload. It records the complete
  mesh file digest, node hierarchy, static matrices, rest TRS, inverse
  binds, influences, optional tangents and original float32 tracks,
  including STEP flags and CUBICSPLINE slopes. One clip per file.
  The rig and weights repeat across clips. No time resampling or compression
  occurs. Material and image metadata stay separate.
* `manifest.json` identifies the input SHA-256, schema, node, primitive,
  optional clip, cache dependency key, artifact sizes and whole-file hashes.
  Check `assets.current_skin` for stale source or selection during import.
  Use `assets.load_manifest_skin` to verify the pair against a trusted
  manifest, or `assets.load_cooked_skin` to validate the linked files alone.
  Both return a normal `bloodshot.SkinAsset` ready for
  `animation.sample_skin` and `animation.skin_positions`. Hashes detect
  changes and do not establish authenticity. Limit inputs to available RAM.

The Bloodshot pin is 9cd73ba4589f3d5d78c5d4eebfe2b875b3bdcc96
(MIT, copyright 2026 Anomaly). The verifier checks the mesh codec bodies,
BMAS envelope and cache key operations from `src/host/io/asset_cache.blood`,
bounds checking from `src/core/codec.blood` and mesh limits from
`src/geometry/mesh/mesh3d.blood`. The adapter removes disk cache policy
and supplies the clip payload and manifest.

## Validation

`examples/animation/run.sh` compares 121 samples each for LINEAR, STEP
and CUBICSPLINE. Corruption tests change counts, hierarchy, joint references,
weights and keys and recompute the payload hash to exercise structural
validation. `examples/assets/rigs.sh --web` compares original and cooked
palettes at nine phases for the [pinned rig files](README.md#animated-import-matrix)
before the native and WebGPU checks. Fox walk produced a 62,272-byte mesh
and 65,912-byte clip with identical files on two runs. Its rest selection
produced the same mesh bytes and a different dependency key.

## External client

Run `examples/assets/client.sh` with Blood 0.0.25, Python 3.10+,
Python Playwright and Chromium at `/usr/bin/chromium`. It packages HEAD,
installs only assets, animation and their Bloodshot dependency in a
temporary workspace, and cooks the generated 10,280-vertex coil there.
Neither player reads the GLB. The native app reads the manifest and both
records from disk. Chromium fetches them from a loopback HTTP server
and calls the same Blood reader compiled to WASM.

The example buffers whole files in its host before supplying 16 KiB
ranges to a [catalog](../../packages/assets/CATALOG.md) with a 2 MiB raw
byte budget. It exercises cancellation, late delivery after reuse,
missing files, hash failure, typed decoding and release. It then samples
17 joints and skins all positions at 0, 1, 3 and 1 seconds with no
additional Blood heap allocations in the sampling loop. The check compares
vertex 2560's Y component across hosts with a tolerance of 0.00001.
This covers CPU skinning. It does not measure rendering or network
streaming performance.
