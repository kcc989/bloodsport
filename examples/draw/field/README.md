# Signal field

See the [graphics gallery](../GALLERY.md) for visual previews or [run Helios from a selective kit](HELIOS.md#reproduce-with-the-source-kit).

See [Depth tiles](TILES.md) for indexed draws and [Print layers](GRAPH.md) for multiple draws in one pass, offscreen targets and dynamic uniforms. [Overprint](PRESS.md) adds compute transfers, dynamic ranges, instancing and a four-sample stencil resolve. [Canopy](CANOPY.md) uses a vertex-only shadow pass, depth comparison and linear-light materials. [Aperture](APERTURE.md) adds GPU-driven compaction, indirect dispatch and draws. [Silk](SILK.md) adds seekable emitters, transparent streaks and planar decals. [Orbit](ORBIT.md) adds linear HDR targets, bloom and exposure. [Glow](GLOW.md) composites HDR particle trails into a second linear attachment. [Beacon](INK.md) adds depth outlines before presentation. [Pond](POND.md) adds picking and visible-object outlines. [Span](SPAN.md) adds spatial anti-aliasing and a supersampled reference. [Transit](TRANSIT.md) adds temporal reprojection with motion and camera cuts. [Vesper](VESPER.md) adds persistent GPU particles and soft depth intersections. [Orrery](ORRERY.md) projects world-space particles with the mesh camera. [Particle ordering](ORDER.md) adds stable compaction and optional back-to-front sorting. [Helios](HELIOS.md) combines opaque HDR lighting, picking, world particles and bloom. The commands below build and verify all fifteen pages.

![Chromium after a pointer click](evidence/moved.png)

Click to move the paired sources. The [Blood app](main.blood) owns a
four-color palette, two buffers, two pipelines, two bind groups and a
sampler. It uploads the pointer position, dispatches the [grid](field.wgsl)
and draws a triangle with the [palette shader](palette.wgsl). One queue
submission covers both passes. **Release** frees the eight objects.
**Rebuild resources** recreates them with new generations.

Use the [triangle prerequisites](../README.md) with WGPU_HOME pointing to
bgpu 0.1.4. Build from the repository root with Blood 0.0.25,
Clang/LLD 19 and Linux x86-64. For the optional browser test install Python
Playwright, Pillow, NumPy and Chromium at /usr/bin/chromium.

```sh
examples/draw/field/build.sh
examples/draw/field/native.sh
python3 examples/draw/field/check.py
node examples/draw/field/bench.mjs
python3 -m http.server 8765 --bind 127.0.0.1 --directory target/field/web
```

Open http://127.0.0.1:8765 in a WebGPU browser. The native test captures
offscreen frames. On Linux SwiftShader, all four visible 640×384 canvas
screenshots matched native RGBA bytes. The test also checks 5,060 texels
per frame against independent integer calculations. Two rebuilds and final
release produced six buffer and three texture destructions, matching all
allocations. Pipeline, sampler and group references are dropped explicitly.
WebGPU controls the timing of underlying memory reclamation.

## Using the portable command API

Use [gfx.Command](../../../packages/gfx/commands.blood) records in a
caller-owned array and supply contiguous payload bytes separately. Export
a thin forwarder to `gfx.validate_commands` as in this example. Pass the
forwarder to [commandDevice](../../../backends/gfx-web/commands.js). A
native Blood program needs no forwarder: it gives the records to
[Commands.issue](../../../backends/gfx-native/commands.blood) with a borrowed
device and its shader strings. A C program initializes a zeroed
[GfxCommands](../../../backends/gfx-wgpu/commands.h). The application owns
shader strings, output attachment and presentation.

The native demos in [native/](native/main.blood) are one Blood program.
[native.sh](native.sh) copies the packages of bgpu from `$WGPU_HOME/packages`
into its build workspace, because Blood does not accept a package with
`.Unsafe` as a Git dependency.

* A handle is generation × 64 + slot. Use slots 1 through 63. Start at
  generation zero and advance that slot once per disposal. Each session
  owns its own table. A slot retires after the largest generation.
* Use `buffer` for uniform or storage buffers with copy-destination usage,
  `texture` for tightly packed RGBA8 source bytes, and `sampler` for
  nearest/linear and clamp/repeat. Upload byte ranges are four-byte aligned.
* Pipeline arguments index application WGSL sources. Entry points are
  `cs` for compute and `vs` and `fs` for graphics. The automatic layout
  accepts group zero with one to four consecutive bindings. Supply whole
  buffers, texture views or samplers, with trailing zero IDs for unused
  slots. Match shader declarations to resources and respect device limits.
* For individual draws, record setup, writes or disposal before passes. Follow with zero or more
  `dispatch` or `render` commands and one final `finish`. Each pass uses
  one group and dispatch or draw. Render clears the supplied single-sample
  output using packed RRGGBBAA and draws a triangle list by vertex ID.
  Use storage buffers for vertex pulling. See [Depth tiles](TILES.md)
  for indexed draws, a second bind group and depth attachments.
* The host validates up to 4,096 commands before device work. A rejected
  batch leaves the resource table unchanged. Dispose groups before their
  dependencies. Pending queue work retains resources through completion.
  Submission does not wait. For CPU readback wait on a mapped staging
  buffer, as in [Capture](../../../backends/gfx-native/capture.blood), or use browser queue completion.
* Use a trusted forwarder and module. Keep command storage, table and
  payload disjoint. Serialize calls per context. WebGPU validates WGSL,
  layout and capabilities. Successful submission means the structural
  checks passed. Handle device errors separately. On loss or driver error,
  close the context and rebuild with a new device and fresh handles.
  The browser example requires reload on loss.

The [benchmark](../reuse.json) covers Blood command planning and validation
only. It excludes GPU and driver execution. No physical GPU was measured.
