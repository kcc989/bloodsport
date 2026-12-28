# Collider lab

![Tick eight after clicking the center box](evidence/motion.png)

Click a box, then use **Step** or **Play** to launch it. Left and right arrows move
the camera. **Wireframe** draws the three moving colliders. **Contour** toggles
the application's [edge shader](edges.wgsl). **Save raw** downloads the last
submitted scene before grading, without browser controls, as tightly packed
RGBA8 rows starting at the top left. Reset restores the initial camera and world.

## Run

Use Linux x86-64 with the root Blood bootstrap, Python 3, Clang and LLD 19,
Rust with the wasm32-unknown-unknown target (tested with 1.91.1), and Cargo.
The build stages an isolated Blood workspace and builds the locked Rapier
backend twice. See [dependencies](../reuse.json) and [Rapier license and
audit](../../../backends/physics-rapier/reuse.json). This is a local development
build. Include third-party licenses when distributing binaries.

```sh
examples/mesh/probe/build.sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory target/probe/web
```

Open http://127.0.0.1:8765 with WebGPU enabled. The interactive host is the
browser. On device loss reload the page to restart. For native offscreen
capture set WGPU_HOME to the [wgpu-native prefix](../../draw/README.md).
The pixel check uses Python Playwright, Pillow and /usr/bin/chromium.
For exact replication use SwiftShader for both hosts.

```sh
export VK_ICD_FILENAMES=/usr/lib/chromium/vk_swiftshader_icd.json
examples/mesh/probe/native.sh
python3 examples/mesh/probe/check.py
```

## Ownership

[Blood](probe.blood) encodes and verifies one 328-byte [BPSC v1 fixture](../../../packages/physics/SCENE.md).
It uses the Solver service directly to retain body handles across host calls.
The sample accepts only this fixture. It advances up to eight 1/60 s ticks per
call with two solver substeps. The app passes its camera to
[gfx.screen_direction](../../../packages/gfx/ray.blood), filters ray hits by
membership and applies velocity and torque to the selected box. Each physical
root drives a scaled mesh and a local marker using Bloodshot Transform3D.
Box half extents are 0.52 visually and 0.55 in the solver so collider edges
remain visible. The fixed ground is excluded from the debug query.

The draw list reuses one indexed cube, one marker, seven materials and one
dynamic line buffer. The renderer receives only pass data, draws and XYZ
pairs. The [web](../../../backends/gfx-web/post.js) and
[native](../../../backends/gfx-wgpu/post.h) post targets own an RGBA8 source
and up to 16 full-screen pipelines. Supply a WGSL vertex entry named
`screen` for three vertices and fragment entries reading a 2D float texture
at group 0 binding 0. Encode the scene into the borrowed view, then encode
one effect into a separate caller-owned output of the configured format.
Submit before resizing or closing. Both operations invalidate borrowed views
when the allocation changes. A zero extent suspends drawing and preserves
the prior allocation. The browser helper allows one outstanding read per
target and checks the 256-byte row-aligned staging budget (32 MiB here).

## Checks

On Linux SwiftShader, seven native frames matched visible browser pixels
exactly inside x [0,960), y [72,580), excluding controls. The center hit
selected key 3. Eight steps moved 41,778 pixels. Removing the 36 Rapier
segments changed 7,098 pixels. Switching from contour to plain changed
487,680 pixels with a fixed camera. The browser's 960×640 download matched
native raw and plain RGBA8 byte for byte. Tests also cover reset, miss,
continuous playback, a 751×515 download, resize during a pending read,
staging limits, same-view feedback rejection and repeated cleanup. This is
a software-rendered correctness check. Hardware timings and cross-driver
pixel identity remain unverified.

![Same pose with wireframe and contour disabled](evidence/bypass.png)
