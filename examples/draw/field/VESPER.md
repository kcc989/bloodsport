# Vesper · Depth-aware GPU particles

![Mist rising through a basalt ravine after one second](evidence/vesper-0.png)

Use the [field build and server instructions](README.md) and open
http://127.0.0.1:8765/vesper.html. Click the lake to relocate the source.
**Step** advances the current buffer by 125 ms. **Play** loops a three-second
burst. Scrubbing replays from its seed. Alternate **Soft** and **Hard** at
one second to inspect the nearest bank. The calibration modes replace the
scene with a depth ramp. The [native host](native/vesper.blood) runs offscreen with
`examples/draw/field/native.sh --vesper`.

| Hard rejection at 1 s | Soft intersection at 1.875 s |
|---|---|
| ![Hard depth](evidence/vesper-1.png) | ![Fading particles](evidence/vesper-3.png) |

## Integrate in a caller-owned graph

For a selective SDK install use `--package gfx --gfx-adapter commands`
with `--gfx-adapter shaders` for both WGSL modules.

[Silk](SILK.md) supports absolute seeking and velocity streaks. Vesper
addresses depth cuts in translucent discs, with an optional in-place
compute step. You can draw CPU-sampled records without dispatching, or
advance state without rendering. [Blood](vesper.blood) owns all handles,
resets, timesteps, burst data and pass order. See [source hashes and MIT
notices](../reuse.json) for the Bloodshot sampler, drag integrals and
coverage adapted here. The [lake and rocks](ridge.wgsl) are original.

1. Allocate a storage buffer of 64 bytes per slot. Supply finite
   `ParticleInst` records in draw order. [pack_particles](../../../packages/gfx/effects.blood)
   writes up to 128 records after a 16-byte header. Copy only the records
   into the buffer, concatenating batches as needed. XY is in target pixels
   from top left, Z is positive linear view depth, size is diameter in pixels.
   Velocity uses the same units per second. RGBA is linear premultiplied.
   Rotation and the birth index are preserved. Age and lifetime use seconds.
2. For [particle_step.wgsl](../../../packages/gfx/particle_step.wgsl), bind
   group 0 slots 0 and 1 to a 32-byte uniform and writable state.
   [gfx.particle_step](../../../packages/gfx/soft.blood) writes two commands
   (upload then dispatch) or returns zero. Pass a byte offset into the CPU
   payload, the uniform and group handles, active prefix length, actual
   capacity and a step of 0–1 seconds. Skip empty prefixes. Limit capacity
   to 2,097,152 records and the adapter's buffer and storage binding limits.
   The kernel checks the bound array length. Each 64-thread group integrates
   independent slots with constant acceleration and nonnegative linear drag.
   Age saturates at lifetime and position and velocity freeze at the last
   live sample. The caller retires or overwrites expired slots. Use the
   same coefficients for repeated dispatches in one batch. Submit separate
   batches to change a uniform in place.
3. Render opaque geometry to linear color and a stored single-sample
   depth texture. End that pass. Bind [particle_soft.wgsl](../../../packages/gfx/particle_soft.wgsl)
   to depth, read-only particle storage and a separate 32-byte style
   uniform in that order. Upload `gfx.soft_particle_style` before executing
   the passes. Use finite near and far planes, positive near for perspective,
   WebGPU depth in [0,1] and the matching reverse flag. Clear depth to the
   far endpoint. The shader reconstructs surface depth, rejects gaps at or
   below zero and scales coverage by the clamped gap divided by the softness
   distance. Distance zero uses a hard cut. Feather controls the soft fraction
   of the radius. Optional age ramps multiply coverage.
4. Load the same color target in a second pass without a depth attachment.
   Use a premultiplied pipeline and `gfx.soft_particle_draw` with the matching
   extent. Draw in caller order, then apply any HDR processing and display
   encoding. Release groups before their dependencies, recreate attachments
   and bindings when resizing, and reseed or restore on a new device.

The discs have constant depth across each sprite. This supports screen-space
effects over opaque surfaces. Use [Orrery](ORRERY.md) for GPU projection of world coordinates and update
them for camera changes. The step does no world collision, sorting or emission.
Layered transparency still depends on submission order. Each slot costs six
vertex invocations even when retired. Reclaim dead ranges for long-lived pools.

## Checks and cost

Run the [gallery verifier](check.py) after the full native run. The
[particle checks](vesper_test.py) compare all 25 state captures to a float64
closed form. Maximum absolute position and velocity differences were 0.000318
and 0.000037 respectively. All three tail guards and immutable attributes
stayed intact. Eight batched steps matched eight incremental steps byte for
byte. Browser readbacks matched native at ticks 0, 8, 15 and 24. At three
seconds the image matched the empty landscape.

The chart covers the frame with a white particle at depth 4. The surface
depth is 3.5 + pixel-center X / 320. All four projection and depth
combinations agreed with the clipped linear gap followed by sRGB encoding
within one 8-bit code. Soft versus hard changed 7,097 pixels at one second,
with peak channel difference 68. All ten visible Chromium captures matched
native within one code.

The 640 × 384 sample uses 14 handles including four buffers (32,848 bytes)
and two attachments (2,949,120 bytes before padding). It uploads 32,768
state bytes on reset and 80 uniform bytes per ordinary tick. The browser
test counts destruction of the two textures and eight buffers including
four staging reads. Native checks zero live handles after disposal.

On Linux x86-64 SwiftShader, Blood 0.0.25 and wgpu-native 29.0.1.1,
the median step for 509 slots was 48.5 µs native and 325 µs in Chromium
156.0.8078.79. The slowest samples reached 992 and 1,375 µs. Each sample
divides one eight-dispatch submission by eight after a separate seed upload
and queue drain. The test skips one warmup and measures 16 batches with
host planning, uniform update, submission and queue wait included. These
software timings exclude rendering and readback. They do not isolate GPU
execution or predict frame rates on hardware.
