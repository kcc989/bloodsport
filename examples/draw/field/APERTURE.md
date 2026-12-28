# Aperture

![Visible candidate field](evidence/dust-0.png)

Follow the [field build and test instructions](README.md). Open
http://127.0.0.1:8765/aperture.html. Click to move the circle. Step
changes each particle's position, size and color. Select 0, 769 or 2560
candidates and try **Full field**. **Arguments** downloads the last
dispatch and both draw records. Append `?rgba` to force the fallback.

For an SDL surface, run `examples/draw/field/native.sh --aperture`
with the [window prerequisites](GRAPH.md). Move the mouse, press Space
to advance the seed, N to cycle the candidate count, A to show all and
Escape to quit. The native window uses RGBA8. The offscreen native proof
tests both formats when BC compression is supported.

## What crosses the CPU boundary

The [Blood application](aperture.blood) owns 16 resources. These are
seven buffers, one texture, four pipelines and four bind groups. Supply
2560 seed words starting at payload word 64 or call `dust_seed`. Setup
uploads the seeds once, along with the indexed core geometry and mask.
Each frame uses eight commands and one 32-byte upload. It needs no host
readback to determine how many particles to render.

1. [Prepare](prepare.wgsl) computes the dispatch dimensions, resets both
   counters and writes the other draw arguments, including zero first
   instances. A count of zero skips work without leaving stale draws.
2. [Compact](compact.wgsl) runs indirectly in groups of 64. It tests
   particle centers against the circle and appends survivors to a storage
   buffer. The final partial group checks the input count. The position
   jitter uses Bloodshot's `bm_hash` ported to WGSL.
3. A single render pass draws [halos](halo.wgsl) with `drawIndirect`
   then [cores](spark.wgsl) with `drawIndexedIndirect`. Particle order
   is unspecified after atomic compaction. Cells do not overlap, so
   reordering cannot change the output. Sort explicitly for ordered alpha.

## Portable command contract

[Indirect buffers](../../../packages/gfx/indirect.blood) provide storage,
indirect and copy usage. Bind them to compute pipelines as `.Indirect`.
End the producer pass before consuming arguments. The host records passes
in one encoder. No explicit host fence is needed between them.

| Blood command | Record in buffer order | Bytes |
| --- | --- | ---: |
| `dispatch_indirect` | x, y, z | 12 |
| `draw_indirect` | vertex count, instance count, first vertex, first instance | 16 |
| `draw_indexed_indirect` | index count, instance count, first index, signed base vertex, first instance | 20 |

Use four-byte aligned offsets. Both draw commands need an explicit render
pass. Preflight checks live handles, byte ranges, compatible layouts,
uploaded index data and conflicting indirect/storage access. Only the GPU
sees generated counts. Bound workgroups, first indices, base vertices and
instance counts in the producer. Leave first instance at zero unless the
device explicitly enables `indirect-first-instance`.

`bc1_texture` takes a single 2D base level with width and height divisible
by four. Supply one eight-byte block per 4×4 texels in row order. Set
`srgb` only for color data. The example's alternating mask is linear.
Request `texture-compression-bc` when creating the device and check
`commands.capabilities.bc1` or `wgpuDeviceHasFeature`. Both adapters
reject unsupported BC1 before publishing a resource. The application
provides RGBA bytes when needed. The host never transcodes a texture.

The feature bit reports format availability. Validate sampling in the
shader stage you intend to use. In the [asset tests](https://github.com/kcc989/bloodsport/pull/384)
SwiftShader on native and Chromium matched the fragment reference but a
compute-only BC1 probe produced incorrect pixels. Native llvmpipe passed
that probe. Use the verified RGBA variant for compute on untested devices
or after a failed stage-specific probe. The host does no device-name filtering.
Use [assets.choose_color_for](../../../packages/assets/variants.blood)
with caller-owned `BC1Support` for this device, transfer function and
`SamplingUse` (.Fragment, .Compute or .Both). Clear evidence after device
replacement. [The ordered probe](https://github.com/kcc989/bloodsport/pull/389)
tests compute before drawing. A later successful fragment draw cannot
establish support for earlier compute work.

## Error handling and timing

Use browser `submitChecked` for setup and diagnostics. Await the result
before reusing that context. A preflight rejection leaves the table
unchanged. A driver or scope error closes the context and returns a
stage and message. Native `gfx_issue_scoped` takes a validation callback.
Its boolean only reports immediate acceptance. Keep callback data alive
until delivery and discard the context after driver failure. Normal
`submit` and `gfx_issue` avoid per-frame diagnostic synchronization.
Handle device loss through the application lifecycle.

Pass an optional borrowed timestamp query set after width and height on
the web, or set `ctx.timestamps` on native. Enable timestamp queries at
device creation. Allocate two entries per compute or render pass, including
implicit passes. Indices restart at zero each submission. Resolve the
results before reuse and keep the set alive until commands are issued.
Native `ctx.used` gives the count for an accepted batch.

After building, run the following from the repository root.

```sh
python3 examples/draw/field/measure_aperture.py > target/aperture.json
```

The [native benchmark](native/aperture.blood) uses RGBA, a 512×320 target, 2560
candidates and a radius of 124. It discards five warmups and records
25 samples. The first two intervals cover host planning and encoding
through queue submission. The next three use pass timestamp pairs and
the queue's timestamp period. Readback synchronizes each iteration outside
the timed passes. Missing timestamps yield null. The missing-entry-point
diagnostic on stderr is intentional. The [record](evidence/aperture.json)
covers Linux software Vulkan. For end-to-end character and physics costs
see [Crossing](../../../scripts/conformance/crowd/README.md), which uses
a different renderer and resolution.

The [independent CPU oracle](aperture_test.py) compares all pixels and
48 indirect argument bytes across six states, including empty and partial
groups. Browser tests also inspect actual indirect calls, scoped failures,
query limits and balanced buffer and texture destruction. These checks
do not establish physical GPU or macOS performance.
