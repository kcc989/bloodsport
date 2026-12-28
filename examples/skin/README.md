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
instance has 10,280 vertices and 20,480 indexed triangles. Tangents are
computed and checked in Blood. The graphics vertex layout consumes positions,
normals and UVs. The texture is an application-generated stripe pattern.

Blood 0.0.25 default native build, Clang/LLD 19.1.7 on a Linux Xeon Platinum
8573C guest. One run of [check.c](check.c), 60 timestamps per batch, gave
the following mean wall times.

| Instances | Vertices per frame | ms per frame |
| ---: | ---: | ---: |
| 1 | 10,280 | 0.282 |
| 10 | 102,800 | 2.637 |
| 50 | 514,000 | 12.952 |

One GLB decode and scratch allocation per batch are amortized across those
60 timestamps. Instances share immutable asset data and retain separate
vertex slices. Timings include sampling, positions, normals, tangents,
packing and index validation. This excludes upload and rendering. This is a CPU throughput test. The browser reloads the
asset and replaces its immutable upload on each committed slider change.
No physical GPU, GPU skinning, native display or continuous frame rate was
tested.

## Provenance

The [pose contract](../animation/README.md#pose-and-draw-contract) documents
the matrix layout. The [Bloodshot pin](../../vendor/bloodshot.lock) is
9cd73ba4589f3d5d78c5d4eebfe2b875b3bdcc96, copyright 2026 Anomaly,
[MIT](../../vendor/bloodshot/LICENSE) with [notices](../../vendor/bloodshot/THIRD-PARTY-NOTICES.md).
The build verifies upstream excerpts including src/geometry/io/gltf3d.blood,
src/geometry/mesh/mesh3d.blood, src/geometry/mesh/transform3d.blood and
src/sim/rigid/math.blood. No external art or motion data is used.

## CPU frame profile

Run `examples/skin/profile.sh` to compare the original separate operations
with the prepared path in the same native binary. It generates the same
fixture, checks every position, normal and tangent at four timestamps within
1e-5, then runs 12 warmups and records 200 frames per case. The time source is
Blood's monotonic clock. Results use nearest ranks, include timing overhead
and exclude GLB decoding, scratch setup, GPU work, simulation and presentation.
The harness checks zero Blood heap allocations during both loops and compares
checksums. Raw samples go to `target/skin/times.csv`.

| Instances | Reference p50 / p95 / p99 (ms) | Prepared p50 / p95 / p99 (ms) |
| ---: | ---: | ---: |
| 1 | 0.521 / 0.715 / 1.002 | 0.322 / 0.918 / 2.639 |
| 10 | 5.280 / 7.530 / 8.287 | 2.700 / 3.249 / 4.257 |
| 50 | 26.675 / 30.192 / 42.863 | 13.761 / 15.418 / 32.696 |

[Stage timings](evidence/profile.txt) from one run on the machine above.
The original 50-instance median spent 18.61 ms on shading frames. The
prepared path computes a shared affine and normal transform for each of
257 consecutive runs of identical influences. It samples an instance-major
palette batch, writes directly to the vertex output, keeps tangent scratch
and validates immutable topology once. The old position and normal scratch
vectors occupied 246,720 bytes together. The new run list and per-instance
palettes have their own setup and storage cost. Mesh order matters. A mesh
with different weights on every vertex has no run reuse.

Timing tails vary on the shared guest. The single-instance p95 and p99
regressed in this run, and 50 instances still exceed 16.67 ms at p99. The
graphics host can consume `animation.sample_palettes` using the existing
[palette contract](../animation/README.md#pose-and-draw-contract). No shader
or instancing backend is added here.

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
