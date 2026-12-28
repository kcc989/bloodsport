# Offline mesh and clip import

See the [installed application](import/README.md) for the optional versioned skin material companion with base color, normal, packed ORM and emissive images.
See [full-rig import](import/README.md#full-eight-mesh-rig-and-facial-animation) for schema 3 skinned surfaces with optional MRP1 and explicit vertex tint error limits.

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

Schema 1 uses 64 lowercase hexadecimal digits for each SHA-256 digest.
Metadata readers reject malformed digest text before payload loading.
`assets.current_skin` checks source and selection freshness only. Use
`assets.load_manifest_skin` to verify the actual payloads.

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

## Optional base color

Pass `--texture path/to/color.png` to the same command to cook a
caller-selected PNG or JPEG with [Pillow](../../packages/assets/TEXTURES.md).
This adds `texture.bmas`, `texture-manifest.json` (source, decoder and
artifact dependencies), and `material.json` using the
[rig viewer's single-atlas convention](../rig-view/COOKED.md).
Select `--filter nearest` (default) or `--filter linear`. The caller
chooses the image independently of the GLB. This does not import PBR graphs.

Use `assets.read_material(bytes, skin_manifest.mesh_sha256)` to check
the mesh binding and filter. Verify the texture payload against
`texture_sha256` before use. Enforce the dimensions and sampler supported
by the target renderer. The example below expects a 64 × 1 nearest atlas.
The rig viewer expects a 1024 × 1024 atlas and its own character layout.

## Bounded local delivery and drawing

Run `examples/assets/stream.sh` on Linux with Blood 0.0.25, pthreads,
Python 3, Pillow 12.1+, Playwright and Chromium at `/usr/bin/chromium`.
This opt-in test generates the coil, cooks it with an explicit atlas,
and exercises the [platform file services](../platform-only/README.md).
Only the local test server provides the browser harness and reference
outputs. The application has no remote asset lookup.

* Native Blood mounts the temporary output directory and reads trusted
  manifests. It stages each BMAS record into a catalog with 16 KiB polls
  and a 2 MiB reservation limit. The platform worker has its own 64 KiB
  buffer. The last chunk waits for successful EOF. The test cancels after
  the first chunk, joins the worker, checks for stale delivery after reuse
  and exercises missing, short, oversized and hash-mismatched files.
  It takes the verified texture, decodes the rig and releases all raw
  reservations before packing both poses with the skin example's code.
* Chromium receives five explicitly selected local files. It cancels a
  pending second read and then uses the platform's 64 KiB FileReader
  chunks to fill caller-owned WASM allocations directly. The browser
  path uses the typed manifest decoder without a second catalog copy.
  It rejects a corrupt texture and releases inputs before upload. It
  compares every vertex component, index and texel with native output,
  releases CPU outputs after upload, draws with the indexed WebGPU host,
  checks changed pixels and exact replay, then closes both targets.
* Both clients retain entire cooked records during synchronous hash
  verification and decode. Chunking bounds transport scratch space.
  Linux /proc/self/status reports VmHWM for the native client including failure
  tests, decode, CPU skinning and output serialization. Catalog reservations
  exclude worker buffers and all decoded arrays. The test does not measure
  browser RSS or physical GPU performance.

### Caller-owned decode jobs

`assets.load_compressed_skin(manifest, mesh, clip, limit)` checks the
combined raw length before inflating either stream. The 2 MiB example
limit excludes packed bytes, scratch, decoded arrays and output buffers.
The synchronous function does not schedule or monitor a job.

* [The native caller](stream/jobs.py) stages five local files in a private
  temporary directory. It caps each compressed input at 256 KiB, starts a
  Linux child with the zlib option on stdin, awaits completion and publishes
  only successful, size-checked output. Cancellation after the decode signal
  kills and reaps that child and drops its private results. Staging and final
  local file copies in the test harness are synchronous. The child only
  computes draw buffers. The test checks exact parity against raw native
  output and rejects truncated input.
* [The browser queue](stream/queue.js) has one active job. Starting another
  rejects the previous promise with AbortError. Each worker receives a
  compiled WebAssembly module and five File objects. It owns an isolated
  single-threaded instance, bounds selected inputs (2 MiB per compressed
  file), and transfers only three copied ArrayBuffers to the page. The
  packed output is 903,936 bytes for both poses, shared indices and RGBA.
  No WASM memory is shared. Job identity prevents stale publication.
  Cancellation terminates the worker, even if its synchronous decoder is
  running. A progress message indicates entry into the decode phase, not
  instruction-level cancellation. The test covers replacement, cancellation
  at that signal, a damaged clip, recovery, stale cancellation and close.
  Success returns the worker and its instance to a single idle slot.
  Request IDs and job identity guard callbacks. Failure, cancellation and
  close retire the worker. Pass `{retainBytes, maxJobs}` to `decodeQueue`
  to customize retirement after a success. Defaults are 8 MiB of retained
  linear memory and 32 completed jobs per instance. Set maxJobs to 1 for
  disposable workers. This bounds idle retention, not peak decode memory.
  Call close when finished. Callers own each returned set of buffers.

### Load to draw measurements

Run `STREAM_TRIALS=7 examples/assets/stream.sh` for fresh native processes
and browser pages plus an untimed corruption and screenshot pass. The
native test measures catalog load through texture validation, then typed
skin decode separately. The browser starts after device creation, shader
source fetch, WASM compilation and a cancellation check. The current
harness includes instantiation and worker startup where applicable.
It reads the five selected files in 20 raw or 7 compressed chunks, verifies the manifests and payloads,
packs two poses, creates the first pipeline and uploads, and stops when the
GPU queue completes the first indexed draw. Reference comparisons and
screenshots follow. Disk caches may be warm. This excludes display latency.

The current harness rotates mode order across trials. The warm path completes
one untimed decode before loading the same five files again on that instance.
It repeats reads and verification from scratch. It does not reuse a pose or
GPU upload. Eight-trial medians with `STREAM_TRIALS=8` on Linux, Chromium
156 and SwiftShader were as follows.

| Compressed input | Ready ms | First draw ms | Max callback gap ms | WASM KiB |
| --- | ---: | ---: | ---: | ---: |
| Page | 54.75 | 150.45 | 43.20 | 4,416 |
| New worker | 79.55 | 173.00 | 17.25 | 4,416 |
| Reused worker | 28.85 | 114.05 | 16.60 | 4,416 |

The separate reuse check found identical vertex bytes and 4,521,984 bytes
of linear memory on each of 12 consecutive reloads. It also verified forced
retirement by job count and memory limit. All four modes reproduced both
poses exactly. Browser process memory and GPU allocations are excluded.

The earlier seven-trial medians used Linux, Chromium 156 and SwiftShader.
Ready includes output copying and worker delivery before GPU upload.
Max gap is the largest interval between requestAnimationFrame callbacks,
clipped to the load-to-ready window, including both boundary fragments.
The test counts browser callbacks during loading, without a running game.

| Selected input and host | Ready ms | First draw ms | Callbacks | Max gap ms | WASM KiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Raw, page | 70.8 | 157.2 | 3 | 45.7 | 4,224 |
| Zlib, page | 71.9 | 160.8 | 2 | 60.8 | 4,416 |
| Zlib, worker | 102.6 | 199.3 | 7 | 17.3 | 4,416 |

The worker kept callbacks running and added startup latency in this run.
All three modes matched the native buffers and replay screenshots exactly.
The separate native compressed job took a median 16.92 ms including
staging, process startup, decoding, two CPU poses and result handoff.
The median child inflate and typed decode took 5.275 ms.

### Earlier allocation comparison

Seven-trial medians on Linux with Chromium 156 and SwiftShader, using
the same harness with the original decoder from 988ae5c and with the
updated decoder. Arrays reserve validated table sizes and the manifest
and clip link share a single mesh hash pass.

| Measurement | Original | Updated |
| --- | ---: | ---: |
| Native catalog load (ms) | 4.779 | 4.750 |
| Native skin decode (ms) | 2.010 | 1.982 |
| Native decode heap allocations | 81 | 29 |
| Native process VmHWM (KiB) | 3,676 | 3,664 |
| WASM linear memory (KiB) | 4,608 | 4,224 |
| Browser decode and pack (ms) | 40.2 | 27.7 |
| Browser load to first draw (ms) | 169.9 | 154.0 |

The earlier launcher wait4 figure included Python memory inherited before
exec. VmHWM isolates this executable. WASM memory measures the linear
address space after packing, excluding browser and GPU allocations.
Catalog reservations peaked at 1,072,572 bytes and returned to zero.
Timing varied substantially. Another seven-trial run measured 147.7 ms
original and 179 ms updated for load to first draw. These samples show a
repeatable allocation reduction and do not establish a latency improvement.
Both poses matched native buffers exactly. At 900 × 600, 128,035 pixels
changed by more than 20 levels in at least one channel between 1 and 3
seconds. Replay matched exactly.

## Reuse a verified skin

Pass a trusted local output directory as `--reuse`. Continue to supply
a new destination and the original GLB, for example after the initial cook.

```sh
python3 examples/assets/cook.py target/coil.glb target/next --node 0 --clip 0 --reuse target/coil
```

The host snapshots the previous mesh, clip and manifest. The Blood cooker
checks the source digest, schema, selection and dependency key. It verifies
both artifact hashes and lengths and decodes the linked pair before reporting
`reused verified mesh and clip`. A miss rebuilds the entire skin. The
previous directory stays unchanged. Imported files and manifests are
trusted local build inputs. These checks do not authenticate the producer.

A hit skips GLB parsing and BMAS encoding. The host still stages and builds
the cooker, reads the GLB, and copies and decodes the cached artifacts.
The [texture cooker](../../packages/assets/TEXTURES.md) independently
checks the previous texture against its encoded source, decoder versions,
canonical dependency manifest and BMAS payload. A hit skips pixel conversion.
Changing the sampler only rewrites the material binding. Recoloring the
atlas can reuse the skin, and changing clips can reuse the atlas.
Each command produces a new output directory. There is no cache server or
automatic directory search.

With Pillow installed, run `python3 examples/assets/check_reuse.py`
to compare cold and reused outputs. The test changes the GLB, selection,
atlas color and sampler and exercises corrupt, missing and malformed files.

## Optional lossless transfer compression

Pass `--zlib` to `examples/assets/cook.py` to emit `mesh.bmas.zlib`
and `clip.bmas.zlib` alongside the original records. Each is one RFC 1950
stream encoded in 64 KiB chunks at level 6. The manifest still describes
the original bytes. A cache hit also writes fresh streams on request.

The caller chooses the representation explicitly. For a compressed record,
call `assets.inflate_record(packed, raw, limit)` with an `assets.Resource`
built from the trusted original byte count and SHA-256. The independent
limit bounds the decoded length. Cap the input before buffering it and
budget the combined records separately. The API rejects inputs over 257 MiB
or decoded lengths over 256 MiB per record. Following the pinned Bloodshot
`src/project/media/probe.blood` approach, it uses Blood's bounded
`std.compress.deflate.inflate_zlib_consumed_into` and checks exact
consumption and output size. It rejects trailing data, truncation, digest
mismatches and oversized output. Pass both verified, inflated records to
`assets.load_cooked_skin` for typed structural and link validation.

The optional transfer saves bytes at the cost of synchronous decompression
and temporary raw storage. For cancellable loads, complete bounded transport
and check the handle generation before starting inflate. The synchronous
call itself has no cancellation point. Do not inflate again when a transport
has already decoded a content encoding.

| Selection | Mesh raw / zlib bytes | Clip raw / zlib bytes |
| --- | ---: | ---: |
| Generated coil, node 0 clip 0 | 574,784 / 168,399 | 497,468 / 44,970 |
| Fox, node 1 clip 1 | 62,272 / 21,973 | 65,912 / 10,505 |
| CesiumMan, node 2 clip 0 | 160,864 / 85,641 | 162,636 / 57,095 |

These sizes used Python zlib 1.3.2. Compressed bytes may differ with codec
versions. The [external client](client.sh) compares the coil's four sampled
values with and without compression in native Blood and Chromium WASM.

## Animated morph companion v1

Use `assets.prepare_glb` or `assets.prepare_gltf` and pass the result
and a `bloodshot.SkinSelection` to `assets.cook_morph`. Save its
`mesh`, optional `clip` and `morph` arrays separately. An empty clip
means the selected node has no skin. Use `assets.load_cooked_morph`
for the mesh and morph pair or `assets.load_cooked_morph_skin` for
all three. Keep the decoded results across frames. The existing mesh
and CLP1 readers continue to read their own files. They omit morph
motion. The old pair manifest does not cover the additional record.

MRP1 is a BMAS v1 Blob with zero dimensions and format. Its payload
uses little-endian uint32 and IEEE float32. There is no padding.

| Payload offset | Field |
| --- | --- |
| 0 | Four ASCII bytes MRP1 |
| 4 | 32-byte SHA-256 of the complete companion file |
| 36 | Companion role, 0 for mesh or 1 for CLP1, which already binds its mesh |
| 40 | Vertex count, target count, key count, interpolation code |
| 56 | Target records, followed by all key times and then all key values |

Each target starts with a nonzero channel bitmask and a float default
weight. Bits 1, 2 and 4 identify position, normal and tangent arrays,
in that order. Each present array stores vertex-count XYZ triples.
The interpolation codes are 0 linear, 1 step and 2 cubic spline. Each
key contributes target-count values in target order. Cubic keys have
three consecutive rows for incoming derivative, value and outgoing
derivative. Defaults may be signed. Times must be finite, nonnegative
and strictly increasing. The reader checks all dimensions and ranges
before reserving each table, validates the dependency and rejects
unknown versions, nonfinite floats, truncation and trailing bytes.
Input limits match the loader at 256 targets, 4,194,304 vertex-target
pairs and 16,777,216 weight scalars. Hashes check consistency only.
Supply trusted files and enforce application byte limits before decode.

[Native and browser conformance](../animation/morph/README.md) covers
dense and sparse sources, both companion roles and static snapshots.
