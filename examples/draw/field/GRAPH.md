# Print layers

![Depth preserved between passes](evidence/loaded.png)

Follow the [field build and test instructions](README.md). Open
http://127.0.0.1:8765/graph.html and toggle depth loading. The gold strip
now covers part of the coral rectangle. Swap the inks to change which
rectangle is closer. The three save buttons download tightly packed
256×160 RGBA8 images from the GPU. [Cleared depth](evidence/cleared.png)
and [swapped inks](evidence/swapped.png) show the other tested states.

## One submitted frame

The [Blood program](graph.blood) allocates 17 resources during setup and
returns a 22-command frame with no per-frame uploads. The caller chooses
the order. The SDK records no scene, scheduling policy or hidden draws.

1. Clear two RGBA8 outputs and one Depth32Float attachment. Draw two
   indexed quads with different viewports, then a scissored procedural
   triangle. Both pipelines use the same uniform buffer at different
   dynamic offsets. Fragments write a base color and an accent.
2. Load both colors. Load or clear depth, draw another scissored
   triangle, store both colors and the new depth.
3. [Compute](weave.wgsl) loads both colors and the stored depth.
   It narrows stripes where depth is below 0.375 and writes the composite
   into an RGBA8 storage texture. Clearing depth also changes the spacing.
4. [Present](present.wgsl) samples the storage texture at twice its
   original dimensions. The six border sections sample the axis directions
   of an RGBA8 cube with a nearest sampler. The caller owns the surface.

## Pass contract

Use the [typed constructors](../../../packages/gfx/pass.blood) and the
[payload validator](../../../packages/gfx/commands.blood) with the
[web](graph.js) or [native](native/graph.blood) host. Existing single-draw commands
also work outside explicit passes with their original clear behavior.

* Use `color_texture` for reusable render targets with sampling and
  copy-source usage. A zero first color handle means the caller's view.
  A second color requires two distinct owned color textures. With `dual`,
  the second attachment is RGBA8. Set `hdr` to use RGBA16Float on the
  first attachment as in [Helios](HELIOS.md). All active
  attachments must have the same dimensions. Use `finish_at` and supply
  the actual surface extent to the host if presenting. Offscreen-only
  batches may omit the surface.
* Record `begin_pass`, zero or more state changes and draws, then
  `end_pass`. New passes reset viewport, scissor and dynamic offset.
  Viewport and scissor use integer pixel rectangles inside the attachment.
  The depth range is 0 to 1. Indexed draws name the same depth handle
  as the pass. A procedural pipeline omits the vertex layout.
* Each attachment independently chooses clear or load, then store or
  discard. Clear colors are packed RRGGBBAA. Depth clear is finite and
  within [0,1]. A stored texture remains ready across submissions. A
  discarded result cannot be loaded, sampled or read back. The external
  surface can only be loaded after an earlier store in the same batch.
* Match `pass_pipeline` flags to the active attachments. The default dynamic
  profile uses one vertex/fragment uniform at group 0 binding 0. Bind
  one buffer and use `uniform_offset` for a 16-byte window at a multiple
  of 256 bytes. Check device alignment and dynamic binding limits first.
  This profile does not combine with the automatic two-group layout.
* WebGPU orders attachment writes, sampled reads and storage writes at
  pass boundaries in a single command encoder. End a render pass before
  dispatch. Validation rejects attachment feedback, nested or incomplete
  passes, invalid loads, mismatched targets and out-of-range offsets
  before submission. A rejected batch leaves the prior table intact.
  The caller handles asynchronous device errors and rebuilds after loss.
* Borrow a stored native texture via `gfx_color_source` only until the
  next mutation. The browser's `read` uses the same aligned staging
  budget as storage textures. Dispose bind groups before their inputs.

A stored single-sample `depth_texture` binds as `texture_depth_2d` for
`textureLoad`. Binding a depth view before the first write is fine. Reading
an unstored, discarded or currently attached depth view fails preflight.
[Canopy](CANOPY.md) adds comparison sampling for depth. Stencil sampling remains unsupported.

## Native keyboard controls

After building, run `examples/draw/field/native.sh --window` on Linux with
SDL2 development headers and a Vulkan presentation driver. The fixed
512×320 [window](window.c) uses the platform SDL bridge, the same WGSL
and Blood command lists, and a non-sRGB RGBA8 or BGRA8 surface. Press
**D** to change depth loading, **S** to swap inks and **Escape** to exit.

After the offscreen test, install Xvfb, XTest, xwininfo, Pillow and Mesa
lavapipe for the isolated keyboard and screenshot check. Select the local
lavapipe ICD path for VK_ICD_FILENAMES if multiple drivers are installed.

```sh
xvfb-run -a -s "-screen 0 1024x768x24" sh -c 'FIELD_XVFB="$DISPLAY" python3 examples/draw/field/check_window.py'
```

## Checks

On Linux SwiftShader, [Playwright](graph_test.py) observed one queue
submission, three render passes, one compute pass, two indexed draws and
three procedural draws for the first frame. All three 512×320 visible
canvas captures matched native output and a CPU reference at every pixel.
The two stored color outputs and the compute result also matched the CPU
and native references byte for byte. Three SDL window captures on Mesa
llvmpipe (LLVM 19.1.7) also matched the SwiftShader reference exactly. The [benchmark](../reuse.json)
measures Blood/WASM command planning and validation on a shared guest.
It excludes the graphics driver and GPU. Hardware performance is untested.
