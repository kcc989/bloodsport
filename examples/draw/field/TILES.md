# Depth tiles

![Front quad with depth enabled](evidence/depth.png)

Use the [field build and test commands](README.md), then open
http://127.0.0.1:8765/tiles.html. Click to shift the compute pattern.
Toggle depth to let the second quad cover the first. Save texture downloads
the 127×64 storage texture as top-first RGBA8 rows without padding.

[Blood](tiles.blood) records the passes, supplies geometry and chooses the
pipeline. The [compute shader](tiles.wgsl) writes a 127×64 texture with
16×8 workgroups of 8×8 invocations and guards the extra column.
The [graphics shader](surface.wgsl) samples the same resource using a second
bind group. Both pipelines share one uniform. The application checks four
limits from the actual device before setup. The 640×384 color view and
device remain caller-owned.

## Indexed API

Use the [typed constructors](../../../packages/gfx/index_pass.blood).
Forward the payload to `gfx.validate_stream` using a generated export.
The [native host](native/tiles.blood) gives the payload to `Commands.issue`,
which always checks its bytes. The [browser](tiles.js) passes true as the last
argument to `commandDevice` and supplies the dimensions to `submit`.
The legacy validator cannot inspect payload bytes and refuses index uploads.

* Set one interleaved layout with one or two consecutive float attributes
  at locations 0 and 1. Each has one to four lanes. A four-byte aligned
  stride of at most 2,048 bytes can include trailing padding. The vertex
  allocation must hold a whole number of records.
* Upload a complete little-endian uint32 index buffer. Validation records
  the largest referenced vertex plus one. The entire index buffer must
  fit the vertex stream even for a shorter draw. Index count is a nonzero
  multiple of three. The first index, base vertex and first instance are
  zero. Set an instance count to reuse the stream.
* The pipeline selects optional back-face culling (CCW front), straight
  alpha blending and depth writes with a less comparison. A depth-enabled
  pass requires a same-size Depth32Float texture and `finish_at(w,h)`.
  The host must report the actual color extent. In this example each draw starts a fresh
  pass, clears color to opaque black and clears depth to 1. The depth
  attachment is discarded at the end. Both quads share one indexed draw.
* A second group requires `two_groups:true` and a bind descriptor with
  `index:1` for that same pipeline. Both groups can share resources.
  Storage textures are RGBA8 compute outputs and sampled render inputs.
  Each dispatch declares its bound storage textures written. A later
  pass or later batch can sample them. The shader owns texel coverage.
  WGSL binding types and validation errors remain device responsibilities.
* Structural rejection leaves the previous descriptors intact and issues
  no commands. Do not reuse a session after a device error. Recreate the
  device and resources. The native capture package is for blocking
  diagnostics and stops the program on mapping failure. Application code should handle loss
  using its own device callbacks.

## Evidence

On Linux SwiftShader all three visible canvas captures matched native
RGBA bytes. Toggling depth changed precisely the 61,440 overlapping pixels.
[Depth off](evidence/flat.png) and [shifted](evidence/shift.png) show both
states. The independent raw readback check covers all 8,128 texels.
A 32,767-byte limit fails and 32,768 succeeds for 512-byte aligned rows.
The packed result has 32,512 bytes. Native code borrows the texture with
`gfx_storage_source` until the next mutation. Browser `read` accepts one
pending read, submits the copy before awaiting mapping and allows teardown
after submission. Both hosts reject out-of-bounds indices, missing compute
writes and mismatched extents. Separate Blood tests cover layout, binding
and generation errors. Physical GPU performance remains unmeasured.
