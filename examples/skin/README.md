# Flex study

![Indexed skin at one second](evidence/bend.png)

The application passes a time to Blood, loads an original indexed GLB, samples
its joint palette, skins positions and shading frames on the CPU and fills
the graphics package's vertex and index buffers. The browser draws the
result with the existing [WebGPU target](../../backends/gfx-web/mesh.js).
Move the time slider and release it to select a different pose.

## Run

From the repository root on Linux x86-64 with the foundation prerequisites
and Python 3, run the following commands.

```sh
scripts/bootstrap.sh
examples/skin/build.sh
python3 -m http.server 3000 --bind 127.0.0.1 --directory target/skin/web
```

Visit http://127.0.0.1:3000 in a WebGPU browser. The build also runs native
validation and a benchmark. For a separate automated proof, use
`python3 examples/skin/check_web.py` with Chromium at /usr/bin/chromium,
Playwright 1.62.0 and Pillow 13.0.0. It serves the build locally, checks
visible pixels and pose changes, and compares the repeated one-second
canvas byte for byte. The test uses software rendering flags in an isolated
browser. Captured on Chromium 156.0.8078.79 with SwiftShader at
[zero](evidence/rest.png), [one](evidence/bend.png) and [three](evidence/reverse.png)
seconds.

## Scope and timing

[fixture.py](fixture.py) generates all geometry, weights and motion from
scratch. The 17 joints are stored in reverse hierarchy order, with inverse
binds, two influences per vertex, rotation and translation tracks. Each
instance has 10,280 vertices and 20,480 indexed triangles. Only the full frame profile computes tangents. The graphics vertex layout consumes positions,
normals and UVs. The texture is an application-generated stripe pattern.

Blood 0.0.25 default native build, Clang/LLD 19.1.7 on a Linux Xeon Platinum
8573C guest. One run of [check.c](check.c), 60 timestamps per batch, gave
the following mean wall times.

| Instances | Vertices per frame | ms per frame |
| ---: | ---: | ---: |
| 1 | 10,280 | 0.141 |
| 10 | 102,800 | 1.134 |
| 50 | 514,000 | 6.030 |

One GLB decode and scratch allocation per batch are amortized across those
60 timestamps. Instances share immutable asset data and retain separate
vertex slices. Timings include sampling, positions, normals,
packing and index validation. This excludes upload and rendering. This is a CPU throughput test. The browser reloads the
asset and replaces its immutable upload on each committed slider change.
The separate compute check below uses software WebGPU.

## Provenance

The [pose contract](../animation/README.md#pose-and-draw-contract) documents
the matrix layout. The [Bloodshot pin](../../vendor/bloodshot.lock) is
9cd73ba4589f3d5d78c5d4eebfe2b875b3bdcc96, copyright 2026 Anomaly,
[MIT](../../vendor/bloodshot/LICENSE) with [notices](../../vendor/bloodshot/THIRD-PARTY-NOTICES.md).
The build verifies upstream excerpts including src/geometry/io/gltf3d.blood,
src/geometry/mesh/mesh3d.blood, src/geometry/mesh/transform3d.blood and
src/sim/rigid/math.blood. No external art or motion data is used.

## CPU frame profile

Run `examples/skin/profile.sh` for three independent native processes.
Each checks positions, normals and full-path tangents at four timestamps
within 1e-5. Each case has 12 warmups and 200 measured frames per process.
The table pools 600 frames per cell using nearest ranks in milliseconds
(p50 / p95 / p99). Blood's monotonic clock includes timing overhead.
The loops check zero Blood heap allocations and matching checksums.
GLB decoding, setup, GPU work, simulation and presentation are excluded.
Raw samples go to `target/skin/times.csv`.

| Instances | Separate operations | Prepared with tangents | Indexed draw without tangents |
| ---: | ---: | ---: | ---: |
| 1 | 0.515 / 1.739 / 2.923 | 0.267 / 0.517 / 1.891 | 0.115 / 0.253 / 0.717 |
| 10 | 5.488 / 7.956 / 13.791 | 2.796 / 3.615 / 5.893 | 1.261 / 2.031 / 3.427 |
| 50 | 28.036 / 33.865 / 51.025 | 14.597 / 21.218 / 33.453 | 6.336 / 7.743 / 10.946 |

[Stage and trial timings](evidence/profile.txt) show the separate shading
frame pass took 19.45 ms at the 50-instance median. Both prepared paths
share one transform per consecutive group of equal weights (257 groups
on this fixture). The draw path skips tangent computation and storage.
Individual draw p99s at 50 instances were 18.03, 8.05 and 9.17 ms on the
shared guest. One exceeded 16.67 ms even before rendering. Arbitrary
meshes may have one group per vertex.

### Two-skin attachment check

Before profiling, `profile.sh` also generates a second GLB with
`fixture.py pair.glb --pair`. Two mesh nodes reference the same bind mesh
using different skins and independently sampled clips. The second hierarchy
has a rotated parent with unequal scale. [pair.blood](profile/pair.blood)
drives one clip forward and the other backward across 121 poses. A world
constraint joins the first chain's final ring to the second chain's initial
ring. At every pose, one skinned vertex on each ring must match the common
socket position within 1e-5 units. Both complete position arrays are evaluated
with reused output storage. The check asserts zero Blood heap allocations
during this loop. This CPU correctness test is outside the timing window.

## WebGPU palette readback

Use `assets.skin_metadata` to size caller-owned buffers. Pack the bind data
once with `animation.pack_bind`. For each frame, pass your instance times to
`animation.sample_palettes` and send its initialized prefix to
`animation.pack_palette`. The resulting data can be copied directly to WGSL
storage buffers at aligned offsets. There is no hidden clock, upload or
graphics dependency. Reloading the GLB in the example's `skin_extract`
foreign-function call is specific to this stateless test.

| Record | Offset in bytes | Contents |
| --- | ---: | --- |
| BindVertex | 0 | position vec4f, W = 1 |
| | 16 | normal vec4f, W = 0 |
| | 32 | four u32 palette indices |
| | 48 | four f32 weights |
| JointMatrix | 0 | mat4x4f, column-major X, Y, Z and origin |

Both strides are 64 bytes. Address matrices by
`instance * metadata.joints + local_joint`. Entries map bind space directly
to world space. Use the original index stream for each instance. The native
header generated by the build checks record sizes and the C smoke test checks
short buffers and two distinct poses.

The browser check dispatches [a compute-only test](parity.wgsl) on the
same 10,280-vertex fixture. [parity.js](parity.js) reads results back and
checks every position and normal component against the Blood WASM CPU output
with absolute tolerance 1e-5. On Chromium 156.0.8078.79 SwiftShader the
maximum position difference was zero for 1, 10 and 50 instances. The maximum
normal difference was zero, 2.3842e-7 and 2.3842e-7 respectively. The test
checks homogeneous lanes as well. The fixture uses nonsingular transforms
and unit weights after normalization. No tangent parity, hardware GPU
performance or frame rate is inferred. The interactive page still uses CPU
skinning and the existing indexed renderer.

### Compact graphics palette

For the [lit renderer](../../packages/gfx/lit.blood), use
`animation.joint_rows(transform)` on a sampled transform or
`animation.compact_joint(matrix)` on a packed column-major entry.
Each returns three float32 rows including translation in the final lane.
[skin_compact](main.blood) writes them into the real `gfx.Joint` record at
offsets 0, 16 and 32. A 50 × 17 joint upload takes 40,800 bytes instead of
54,400. Bind inputs and instance ordering are unchanged. Nonfinite values
or a perspective bottom row fail conversion. A singular affine position
matrix is representable. Validate the blended transform with
`surface_map` before using its inverse transpose. `pack_bind` requires unit
input normals within 0.001 squared-length error.

The browser test uses a temporary native CPU reference generated by
`check` and compares every computed position and normal against both
native Blood and WASM. Chromium 156.0.8078.79 SwiftShader measured maximum
absolute error zero at one instance and 2.3842e-7 at 10 and 50 instances
with **both** strides. The native check also corrupts each matrix lane
in turn. This tests software WebGPU compute and excludes upload timing.
