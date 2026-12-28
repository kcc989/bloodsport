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
| 1 | 10,280 | 0.558 |
| 10 | 102,800 | 5.301 |
| 50 | 514,000 | 27.599 |

One GLB decode and scratch allocation per batch are amortized across those
60 timestamps. Instances share immutable asset data and retain separate
vertex slices. Timings include sampling, positions, normals, tangents,
packing and index validation. Fifty instances exceed 16.67 ms even before
upload and rendering. This is a CPU throughput test. The browser reloads the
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
