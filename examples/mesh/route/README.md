# Inspect a Detour route

![Visible Chromium page](evidence/start.png)

This independent application uses [gfx.Draw](../../../packages/gfx/draw.blood)
and the [native](../../../backends/gfx-native/list.blood) or
[browser](../../../backends/gfx-web/list.js) host directly. It imports an
indexed GLB cube, creates a second indexed marker mesh and draws an XYZ
debug line list. The application owns the route, transforms, palette,
event loop, color attachment, encoder and submission. No rig or animation
package is needed.

## Run

After `scripts/bootstrap.sh`, use Linux x86-64 with Clang 19, LLD, Python
3, Git, C++17 and ar. Building fetches the pinned
[Detour sources](../../../packages/nav/reuse.json) on first use. The
existing SDK navigation bridge computes eight corners around two barriers.
Both hosts read the same binary path. No Detour library ships to the browser.
The GLB uses the same [Bloodshot-backed decoder](../main.blood) as the
indexed cube. See [reuse details](../reuse.json).

```sh
examples/mesh/route/build.sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory target/route/web
```

Open http://127.0.0.1:8765 in a WebGPU browser. For the native host set
`WGPU_HOME` to the [bgpu prefix](../../draw/README.md). The
window requires SDL2 development headers and a Vulkan presentation driver.

```sh
examples/mesh/route/native.sh --window
```

Move horizontally to scrub between path corners. Up and Down change the
camera. Space plays the marker. Toggle the route with the page button or
left-click in the window. R rebuilds device resources while preserving
progress, camera and debug selection. Escape closes the window.

The web host handles device.lost by requesting a fresh adapter and device.
The recovery test triggers device.destroy(). The native host handles
outdated or lost surfaces and supports a deliberate surface and device
restart with R. An unexpected native device failure may require a process
restart. No physical GPU removal or hardware timing was tested.

## Draw contract

A native Blood program uses `gfx_native.DrawList` and gives it the text of
list.wgsl. [native.sh](native.sh) shows the build. A window in C uses
[list.h](../../../backends/gfx-wgpu/list.h): it includes the header that
Blood generates before it, and compiles with C23 and
`--embed-dir=backends/gfx-web`. In JavaScript import drawList and supply
the text of list.wgsl. No method submits a queue.

| Operation | Blood | C | JavaScript |
| --- | --- | --- | --- |
| Borrow a device, choose color format and draw capacity | DrawList.open | dl_open | await drawList |
| Create triangles or reserve debug vertices | add_mesh, add_lines | dl_mesh, dl_lines | list.mesh, list.lines |
| Replace XYZ data in place | update | dl_update | mesh.update |
| Create or rewrite solid color | add_material, paint | dl_material, dl_paint | list.material, material.update |
| Create or resize a depth attachment | resize | dl_resize | list.target, target.resize |
| Validate, upload and record a clear pass | encode | dl_encode | list.encode |
| Release child resources | remove_mesh, remove_material | dl_mesh_close, dl_material_close, dl_target_close | handle.close |
| Release context | close | dl_close | list.close |

1. Supply tightly packed float32 XYZ positions and u32 triangle indices.
   Triangle updates must keep the vertex count. Lines reserve a vertex
   capacity and accept any complete segment prefix within it. For example,
   pass the first `6 * batch.segments` floats produced by
   [physics.World.debug_vertices](../../../packages/physics/debug.blood).
   This shape is compatible with the physics API. The rendered data here
   comes from Detour.
2. Each 16-byte Solid stores RGB and an unlit fraction. The shader uses
   world-space face derivatives for flat lighting. Lines are unlit.
   The 96-byte DrawPass stores a perspective Camera, RGBA clear value,
   world-space direction toward the light and ambient strength.
3. Each 64-byte Draw indexes the mesh and material tables. The Blood list
   owns these tables, and its add methods give the indexes.
   First/count select triangle indices or line vertices. The three float4
   rows multiply homogeneous positions. Supply a Float32Array for the
   pass and a Uint32Array **view** of Blood draw memory without converting
   the embedded floating-point lanes. Invalid ranges fail before GPU writes.
4. Resize the depth target to match the caller's single-sample color view.
   Skip rendering while either dimension is zero. This pass clears color
   and depth. Triangles write depth, lines test depth without writing it.
   Draw lines last. Submit the encoder before updating or releasing any
   resource in that slot. Use separate contexts for independent outstanding
   batches. In C, never copy the owners. Close children before the context.
   JavaScript also closes outstanding leases on list.close().

## Reproduce the checks

Install Chromium at /usr/bin/chromium, Playwright and Pillow. For the
recorded comparison set VK_ICD_FILENAMES to Chromium's SwiftShader Vulkan
ICD for the native offscreen run. Use llvmpipe instead for X11.

```sh
examples/mesh/route/native.sh
python3 examples/mesh/route/check.py
xvfb-run -a -s "-screen 0 1024x768x24" sh -c 'ROUTE_XVFB=$DISPLAY python3 examples/mesh/route/check_x11.py'
```

The last command needs XTest and xwininfo on a dedicated virtual display.
[Window](evidence/window-start.png) · [Offscreen](evidence/native-start.png)
· [Debug hidden](evidence/hidden.png) · [Restored](evidence/restored.png)

On SwiftShader, five native and Chromium scene pairs matched exactly after
cropping the 72-pixel header and 60-pixel footer. Tests allow a one-level
RGB difference. Counts from WebGPU creation calls were 14 buffers, 14 bind
groups, two render pipelines and one depth texture. Scrubbing and switching
between 46 and 37 draws created no additional objects in those categories.
Resizing from 960×640 to 768×512 created one new depth texture. Each device
restart rebuilds the entire set. Driver allocations were not measured.
