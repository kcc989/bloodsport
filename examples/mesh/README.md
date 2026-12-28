# Indexed glTF draw

See the [collider lab](probe/README.md) for live physics lines, ray picking and an offscreen pass with custom WGSL.

See the [route inspector](route/README.md) for the reusable multi-mesh pass, native window and WebGPU device recovery.

This application loads an original cube through `assets.load_glb`, which
uses the vendored Bloodshot primitive reader and generates missing normals.
The application supplies a tiled RGBA8 texture and tint, creates an eye and
camera basis with Bloodshot V3 operations, and updates them from pointer
events. A WebGPU pass draws 36 indices with depth testing and a fixed
directional light. The shader and texture are specific to this example.
There is no glTF scene traversal or glTF material import here.

![WebGPU page at startup](evidence/orbit.png)

## Run

From the root after `scripts/bootstrap.sh`, use Linux x86-64, Clang 19,
LLD, Python 3 and Blood 0.0.25.

```sh
examples/mesh/build.sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory target/mesh/web
```

Open http://127.0.0.1:8765 with WebGPU and move the pointer.
The isolated build runs Blood checks and tests, emits a freestanding
WASM module and a native shared library, generates the GLB, and exercises
the native ABI with good and malformed input. Native checks cover packet
production only. The mesh graphics backend is currently browser-only.

To test the presented page, run `python3 examples/mesh/check_web.py`
after the build. Requires Linux `/usr/bin/chromium`, Playwright and Pillow.
It sends pointer events to the real page, checks the near face over the
last-submitted back face, resizes and validates rejection and cleanup.
The test uses local SwiftShader flags. Leave the Vulkan surface enabled
to include WebGPU content in Chromium screenshots.

The [front](evidence/front.png) and [left](evidence/left.png) images are
full 800×540 browser screenshots. The test writes these and the initial
and resized pages to `target/mesh/*.png`. They include browser-rendered
text and use CSS pixels. They are separate from the CLI's 640×400 raw
triangle frames and should not be compared against that baseline.

## Render input contract

Generated declarations live in `target/mesh/mesh.h`. WASM uses the same
little-endian records and (pointer, element count) slice arguments. Provide
disjoint, aligned buffers. Discard all outputs when an export returns zero.
Refresh memory views after any WASM call that may allocate.

| Producer | Output consumed by meshTarget |
| --- | --- |
| `mesh_decode` | `gfx.Indexed` with two u32 counts. Prefix of `gfx.Vertex` records (32 bytes, xyz, normal xyz, uv in f32) and u32 triangle indices. UV origin is upper left after reversing Bloodshot's V conversion. The demo reserves 24 vertices and 36 indices. |
| `mesh_material` | `gfx.Material` with four f32 tint channels and u32 width and height. Separate tightly packed RGBA8 pixels, nearest filtering. |
| `mesh_camera` | `gfx.Camera`, four f32x4 rows. Right and up include projection scales, forward includes near, eye includes far. A zero extent skips submission. |

Await `meshTarget(canvas, device, code, input)` before releasing upload
arrays. It owns the immutable vertex, index and material buffers, texture,
uniforms, pipeline and resize-dependent depth attachment. Each
`submit(width, height, camera)` copies the 16-float view and submits one
indexed pass. Use `close()` to unconfigure and destroy the resources.
Close is idempotent and stale submissions throw. The caller owns the
device. No resource registry, general shader layouts, shadow maps,
skinning or instancing are implied by this pass.

[Source ledger and frame interval measurements](reuse.json)
