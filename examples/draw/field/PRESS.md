# Overprint

![Three instanced diamonds with a stencil mask](evidence/coral.png)

Run the [field build, native and test commands](README.md). Open
http://127.0.0.1:8765/press.html. **Next mip** switches the source palette
between [coral](evidence/coral.png), [mint](evidence/mint.png) and
[iris](evidence/iris.png). **Invert mask** shows the second layer
[outside the first](evidence/inverted.png). Download the storage buffer,
uniform buffer or copied RGBA8 result using the buttons below the canvas.

## What one frame does

The [Blood example](press.blood) owns 19 resources and records 19 commands
per frame, including a four-byte upload and the final submission marker.

1. [Compute](press.wgsl) loads a generated BGRA8 array mip, an R8 intensity and
   an sRGB tint. It writes two palette records and two shape records.
2. Clear a 1,024-byte uniform buffer. Copy four 16-byte records to offsets
   0, 256, 512 and 768. Clear the last storage record after the copy.
   Staging reads verify the original changed while the copy survived.
3. Draw two [indexed layers](stamp.wgsl) of three instances each. The
   first writes stencil reference 1. The second tests equality against
   1 or 0. Each draw selects two independent uniform offsets.
4. Resolve four samples per pixel into an RGBA8 target. Discard the
   multisample color and depth/stencil contents. Copy the resolved image
   to a second texture and present the original through a fullscreen draw.

## Portable transfer API

The [constructors](../../../packages/gfx/transfer.blood) produce the same
32-byte commands as the [pass API](GRAPH.md). Resource tables remain local
to one device. Setup and host uploads precede encoder work. Copies and
clears can occur between passes in the same submission. A rejected batch
leaves the table untouched and issues no commands.

* Use **copy_buffer** and **clear_buffer** with a nonempty byte range.
  Both offsets and lengths must be multiples of four. Source and
  destination buffers must differ. GPU writes to index buffers are
  rejected because the validator scans their contents on host upload.
* **copy_texture** accepts a stored color or compute output and a
  distinct, same-sized RGBA8 color destination. It copies the full
  single-sample image. To clear a texture, begin a pass with a clear
  color and end it without drawing.
* **sampled_texture** accepts 1 to 14 caller-provided mip levels. Format
  choices are RGBA8, BGRA8, SRGB8 (RGBA8 with sRGB decoding) and R8.
  The caller supplies top-first tightly packed rows, largest level first.
  Halve each dimension with integer division and clamp to one. A chain
  may stop early. For arrays and cubes, pack every layer of level zero,
  then every layer of level one, and so on. Use `view:.Array2D` for 1–256
  layers or `view:.Cube` for six square faces in +X, −X, +Y, −Y, +Z, −Z
  order. Plane views have one layer. Each view spans the whole texture.
* [check_mips](../../../packages/gfx/mip.blood) accepts actual device
  dimension and array-layer limits and the total source byte length.
  It checks the SDK cap of 8192 texels per axis and the entire upload
  range, including the source offset. The returned `MipStatus` separates
  bad extents, view shapes, level counts, unsupported limits and capacity.
* `generate_mips` writes the lower levels into the caller's word buffer
  before upload. Use a four-byte aligned source and linear RGBA8 or
  BGRA8. Every channel is averaged independently with nearest integer
  rounding. Odd trailing rows and columns participate. No blending occurs
  across layers or cube seams. Premultiply alpha first if required. Supply
  sRGB and R8 chains manually. The example averages checkerboard layers
  once during setup, then selects both level and layer with **Next mip**.
* [typed_group](../../../packages/gfx/bindings.blood) pairs four handles
  with their expected binding kinds, padding unused trailing entries with
  `.Empty`. The table checks live resource kinds and sample dimensions
  before host calls. Use `.StorageImage` for a storage texture even for
  its later sampled read. WebGPU validates actual WGSL layout and access.
* **uniform_pipeline** accepts one or two dynamic ranges at consecutive
  group-zero bindings. Sizes are 16-byte multiples up to 65,536 bytes.
  Set the second size to zero to omit binding 1. **uniform_offsets** uses
  256-byte aligned offsets. Each window must fit its buffer. The two
  bindings may reference the same uniform buffer. Query device limits
  before setup. This explicit layout excludes automatic second groups.
* **begin_resolve** needs a four-sample RGBA8 source, a distinct
  single-sample RGBA8 destination and optionally a four-sample
  Depth24PlusStencil8 texture of the same size. Set **four_samples**
  and **offscreen** on the pipeline. For single-sample depth/stencil,
  use **begin_stencil**. Depth and stencil share load/store policy.
  **Replace** writes the 8-bit reference on depth pass. **Equal** tests
  it without writing. The profile supports one resolved color per pass.
* [Browser](../../../backends/gfx-web/commands.js) **readBuffer** takes
  a live handle, offset, size and byte budget. One texture or buffer read
  can be pending per context. It submits the copy before awaiting mapping,
  so disposing the source afterward is safe. For Linux diagnostics,
  [capture_buffer](../../../backends/gfx-wgpu/capture.h) blocks on mapping.
  Borrow the current handle with **gfx_buffer_source** immediately before
  use. Provide enough destination storage and a separate staging budget.
  Structural validation does not catch driver errors or device loss.

## Evidence

On Linux SwiftShader [Chromium](press_test.py) matched [native](press.c)
at every pixel in all four 512×320 frames, including mixed coverage on
edges. Copied resolves matched the displayed images. Independent expected
bytes matched the full 64-byte storage and 1,024-byte uniform buffers.
Checks cover rejected uploads and copies, malformed mip chains, mismatched
attachments, out-of-range offsets, stale handles, read budgets and cleanup
during mapping. [Timing](../reuse.json) covers Blood planning and validation
only. Hardware GPU and macOS execution remain unverified.
