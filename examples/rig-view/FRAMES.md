# Morphing surface frames

![Reflected running pose with a tangent-aligned highlight](evidence/frame-wide.png)

[Second shape key](evidence/frame-tall.png) · [50 characters in SDL](evidence/frame-window.png)

Use this path when changing vertex positions also changes the surface
directions used for lighting. It shares the [position-only path](MORPH.md)
and consumes five storage bindings plus the existing view uniform.

## Reproduce

Use the [same prerequisites](MORPH.md#run). Run
`examples/rig-view/morph.sh --frames` from a committed checkout for an
independently installed SDK comparison. For interactive use run

```sh
examples/rig-view/build.sh
python3 examples/rig-view/knight.py --frames
RIG_FRAMES=1 RIG_LOW=1 examples/rig-view/native.sh --window
python3 -m http.server 8765 --bind 127.0.0.1 --directory target/rig-view/web
```

Open [Surface frames](http://127.0.0.1:8765/?mesh=frames&shadow=512).
Click to pause, move to scrub, press V to download the visible positions
and frames. S toggles shadows. The lighting uses a directional highlight
aligned with the deformed tangent.

The [CC0 KayKit source](CHARACTER.md) supplies the mesh, normals, atlas,
skin and running animation. The [fixture generator](knight.py) supplies
a projected horizontal tangent field with both handedness signs, independent
of UVs. These tangents describe the brush direction. UV normal mapping needs a UV-derived basis.
It derives direction offsets from the Jacobians of the two shape changes,
then right-multiplies each inverse bind by a scale of (−1.08, 0.92, 1.25).
Neither transformed vertices nor CPU answers are embedded in the GLB.

## Packed inputs

Install gfx with hosts. The installed shader is
[backends/gfx-web/lit.wgsl](../../backends/gfx-web/lit.wgsl).
[backends/gfx-wgpu/lit.h](../../backends/gfx-wgpu/lit.h) embeds this
same source. Put the installed gfx-web directory on Clang's embed path.
Select `LitAtlas.frames` in native code or `frames: true` with
[litTarget](../../backends/gfx-web/lit.js) in the browser. Set LitView
focus.w to 2 and send its 112 bytes. This variant excludes the Studio
lighting and strip extension.

Use [gfx.morph_frame_layout](../../packages/gfx/lit.blood) to check
binding sizes before allocation. Keep the original bind rows and palettes.
Pack the following contiguous float32 sections into the immutable offset
buffer at binding 8. All values must be finite.

| Section | Order | Floats per record |
| --- | --- | --- |
| Base frame | Vertex | Normal XYZ, tangent XYZ and handedness (+1 or −1) |
| Deltas | Target, then vertex | Position XYZ, normal XYZ, tangent XYZ |

Supply zero offsets for absent channels. Send signed coefficients at
binding 9 in instance order, one float per target. When culling, compact
the weight row and palette together. Update the mesh cache revision for
any change in base data or offsets.

## Output and failure handling

The compute pass applies offsets before skinning. It takes the inverse
transpose of the weighted linear transform for normals, projects transformed
tangents onto the resulting normal plane, normalizes both and flips
handedness for negative determinants. The CPU oracle uses
[animation.skin_frames](../../packages/animation/skin3d.blood).
For a singular blend or degenerate frame the GPU writes zero to both
records, including handedness, and the fragment shader can fall back
to geometry derivatives. CPU skin_frames reports SkinError.Geometry.
Use CPU validation when the application requires synchronous rejection.

For N active vertices, the output buffer starts with N 16-byte LitVertex
records. The **last** 32N bytes contain one normal XYZ plus zero padding
and one tangent XYZW per vertex. The unused capacity and receiver vertices
lie between the sections. Native callers can query this tail with
`lit_frame_range` and copy it after dispatch. Browser
`readVertices(limit,true)` snapshots both ranges into a single 48N-byte
array, with all positions first. Pass the byte limit explicitly.

For 3,716 vertices, 41 joints, two targets and 50 slots, the offset buffer
is 371,600 bytes. Setup uploads total 4,794,072 bytes. Each visible instance
needs 1,968 palette bytes and 8 weight bytes per frame, plus 176 shared
bytes per frame. Output storage is 8,918,400 bytes plus 64 receiver bytes.
Drawing requires no readback.

## Comparison

At phases 0, 30 and 90, native and browser SwiftShader results matched
the CPU reference for all 3,716 vertices within 1.20e-7 for positions
and 1.79e-7 for normal and tangent components. Handedness matched exactly.
The browser also checks orthogonality, a known reflection, singular
output after a valid pose, malformed streams and insufficient budgets.
Six scene crops across one, ten and fifty instances agreed within one RGB
level between the two hosts. The SDL llvmpipe check under Xvfb exercised
pause, scrubbing, shadow changes, culling and resizing. All runs used
software rendering.

The [synchronized benchmark](reuse.json) reported p50 completion times of
48.8, 142.9 and 354.2 ms for 1, 10 and 50 instances. Corresponding p95
times were 112.3, 374.1 and 755.4 ms. The shared SwiftShader guest did
not sustain 60 Hz. These times include a blocking poll on every frame.
They cannot predict hardware GPU throughput.
