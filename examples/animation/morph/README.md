# Morph targets before skinning

![The same indexed mesh at three clip times](morph.png)

## Using the optional path

1. Select a GLB node, primitive and optional clip with
   `assets.load_morph(data,node,part,clip)`. Load the matching base
   primitive with `assets.load_glb`. For a skinned node use
   `assets.load_morph_skin` to get both the ordinary skin and the selected
   node's morph data. This leaves the existing TRS-only API unchanged.
2. Allocate one weight per target and one scratch vector per vertex.
   Call `animation.morph_weights(morph,seconds,mut weights)`.
   Node weights override mesh weights. Absent defaults are zero.
   A weight channel overrides the defaults, holds endpoints, and uses
   STEP, LINEAR or CUBICSPLINE interpolation. Signed overshoot is legal.
   The skeletal duration covers TRS tracks only. Include the last morph
   key when choosing the playback interval.
3. Pass base mesh positions and the weights to `animation.morph_vectors`
   with `.Position`. Pass that scratch output to `animation.skin_positions`
   with the current palette. Apply `.Normal` and `.Tangent` to base XYZ
   vectors as needed, keeping the original tangent W. Normalize directions
   after the final transform. Each instance owns its own scratch and clock.

The adapter reuses the pinned Bloodshot GLB parser and finite vector reads,
the skin adapter's bounds checks, and the existing Hermite evaluator.
The loader accepts dense float32 VEC3 target attributes and float32 scalar
weights. Missing channels add zero. It limits each primitive to 256 targets
and 4,194,304 vertex-target pairs. Bound input sizes separately. The direct morph
path excludes sparse accessors, multiple buffers, other nodes' weight tracks
in a combined skin clip and required extensions. The standalone loader
reads the selected weights and does not evaluate unrelated channels.
It is not a full glTF validator. Cooked asset layouts are unchanged.

## Reproducing the comparison

Supply the two GLBs under `target/assets` from the following Khronos
glTF-Sample-Assets revision. Check [hashes](samples.sha256) before use.

* [AnimatedMorphCube](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/AnimatedMorphCube/glTF-Binary)
  by Microsoft, 2017, [CC0](https://creativecommons.org/publicdomain/zero/1.0/).
* [MorphPrimitivesTest](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/MorphPrimitivesTest/glTF-Binary)
  by ft-lab, 2018, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  The test uses the uncompressed model.

Run `examples/animation/morph.sh` with Blood 0.0.25, Python 3, Pillow 12.1+, Playwright
and Chromium at `/usr/bin/chromium`. It builds native and WASM libraries,
serves temporary files on loopback and writes `target/morph.png`.
No network asset requests or redistributable copies of the GLBs are needed.

The [native harness](test.py) checks both default-weight primitives and
compares 72 samples each of the original cube and a temporary CC0 derivative
with an added joint rotating 90 degrees about Z and a translation. Adding
offsets after skinning gives different answers. The independent Python
decoder checks every position, mesh-space normal, tangent delta and weight.
Peak absolute error was 6.77e-8. Blood asserts no heap allocations during
weight sampling and accumulation after import. Tests include malformed
counts, duplicate channels, sparse inputs, out-of-bounds and nonfinite data.

The same 144 rows matched exactly on WASM. A [test compute shader](morph.wgsl)
used independently extracted vectors, WASM weights and the known rigid
transform for the derivative. Peak difference against native was zero on
Chromium SwiftShader. Only positions undergo the rigid transform. The
image shows the original cube in mesh space scaled by 100 with a test
material. It uses GPU readback followed by the existing indexed WebGPU
mesh target. This is a conformance example, with no hardware GPU timing
or production GPU morph pipeline claim.

## Owned sparse and multi-buffer path

Use [asset preparation](../../assets/README.md#preparing-sparse-and-multi-buffer-inputs)
for sparse or split inputs. The [fixture adapter](sparse.py) takes the
temporary one-joint cube and derives a sparse GLB and a two-buffer glTF
from the same vertex values. It patches both skin attributes, three
target channels and the weight animation. Buffers are supplied in reverse
lookup order with a non-aligned first length. Both prepared outputs must
match the original base color and 72 sets of skinned positions. Native
tests also reject missing names, short data, insufficient budget, views
that run outside one buffer, duplicate, descending or out-of-range
indices and an oversized patch count.

The benchmark measures one preparation, mesh, material and paired track
selection plus 72 pose evaluations. Values are the median across 11
batches of 25 complete calls. Timing excludes file I/O, WASM input copies,
GPU work and presentation. Pose evaluation after import checks the Blood
heap allocation counter. No new network asset is needed.

| Input | Native µs | Chromium WASM µs | Maximum difference |
| --- | ---: | ---: | ---: |
| Dense GLB | 49.28 | 88 | 0 |
| Sparse GLB | 67.42 | 108 | 0 |
| Two-buffer sparse glTF | 69.25 | 108 | 0 |

## Surface and snapshot integration

`animation.morph_surface` takes the matching skin and morph data, sampled
weights and palette. Supply reusable position, normal and optional tangent
outputs. It applies offsets in mesh space, skins the positions and transforms
the normals by the inverse transpose. It projects tangents onto the final
normal plane and flips handedness for a reflection. The API rejects
degenerate frames when requested. The CC0 cube has some tangents parallel
to their normals. The example requests an empty tangent output because
BMAS mesh v1 and the indexed draw here only use positions, normals and UVs.
A separate test covers valid tangent deltas, reflections and invalid axes.

The lower row uses three **static poses** cooked by native Blood from
the sparse derivative. The [snapshot harness](snapshot.py) verifies
positions, normals, triangle order and rejection of damaged mesh data.
The browser loads each native BMAS mesh through WASM and sends restored
vertices and indices to the shared WebGPU renderer. The surface operation
uses caller buffers without Blood heap allocations. Cooking and restoring
allocate separately. The snapshots do not contain the original morph
tracks, skeleton, texture or other material properties.

The same harness checks both MorphPrimitivesTest parts against the source
red and green base factors and compares the exact embedded JPEG bytes.
The display uses solid comparison colors. Texture decoding and PBR shading
are outside this comparison.

Each snapshot occupied 976 bytes. Comparing the base to the thin and
ramp views at a 16-level RGB threshold changed 36,840 and 13,550 pixels
respectively in the restored row. The upper row changed 26,877 and 3,834
pixels. These observations use SwiftShader, with no hardware timing inference.

## Animated restore

The optional [MRP1 record](../../assets/COOKING.md#animated-morph-companion-v1)
retains default weights, target vectors and animation. The lower row
now draws the WASM animated restore after comparing it to each native
snapshot, including the normals. The [cache test](cache.py) rebuilds
the same artifact twice and checks both outputs byte for byte.
It also submits damaged and mismatched records, including malformed
layouts with recomputed outer checksums.

| Source | Mesh / clip / morph bytes | Native µs | Chromium WASM µs | Max native vs WASM difference |
| --- | ---: | ---: | ---: | ---: |
| Cube | 976 / 0 / 3388 | 17.96 | 76 | 0 |
| Sparse one-joint derivative | 976 / 1428 / 3388 | 95.13 | 204 | 0 |

Each call restores the records and evaluates 72 positions and normals
per vertex. The median is across 11 batches of 25 calls. Drawing and
transport are excluded. The hot loop checks zero Blood heap allocations.
The derivative computes transformed normals and positions for every
sample. The earlier preparation benchmark computes only positions,
so its timings measure a different workload.
