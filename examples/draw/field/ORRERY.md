# Orrery · Perspective particle billboards

![Vapour rising among brass vanes](evidence/orrery-0.png)

Follow the [Signal Field build and server instructions](README.md), then
open http://127.0.0.1:8765/vesper.html?world or use the Orrery link in
[Vesper](VESPER.md). Click left or right to orbit and dolly the camera.
The world stays frozen until you press **Play** or **Step**. Switch
between **Soft**, **Hard** and **Vanes only** to see the occlusion and
the unlit gaps in the rings. **Reset** restores the central camera at
one second. The native host renders the same cases offscreen with
`examples/draw/field/native.sh --vesper`.

| Left viewpoint | Right viewpoint |
|---|---|
| ![Wide angle](evidence/orrery-1.png) | ![Closer camera](evidence/orrery-2.png) |

## Reuse with a mesh camera

The [pinned Bloodshot](../reuse.json) particle shader uses a translated 2D
head position. Orrery keeps the Bloodshot sampler, drag integrals and
premultiplied records. Its separate [projection shader](../../../packages/gfx/particle_project.wgsl)
uses the positive-forward [Camera](../../../packages/gfx/mesh.blood)
convention of [lit.wgsl](../../../backends/gfx-web/lit.wgsl). A selective
SDK install needs `gfx` and the `commands` and `shaders` graphics adapters.

1. Supply a world-space position, diameter, velocity and acceleration to
   [Vesper's simulation](VESPER.md) or populate a storage buffer of
   64-byte records yourself. The [example](vesper.blood) converts the
   sampled burst once at reset. Allocate another storage buffer with the
   same capacity for each simultaneously resident view.
2. Bind an 80-byte uniform, read-only world buffer and distinct writable
   projected buffer to group 0 slots 0, 1 and 2. Call
   [gfx.project_particles](../../../packages/gfx/billboard.blood) with
   payload and command slices, payload byte offset, uniform and group
   handles, active prefix count, capacity and a `BillboardView`.
   Success emits two commands. Check for zero on invalid input. Place
   the upload before any dispatch and the projection dispatch **after**
   simulation. Camera changes alone require only projection and rendering.
3. The uniform carries the camera's four rows followed by target width
   and height as floats, near fade distance and a u32 count. Use unit
   orthogonal axes, positive projection scales and finite depth planes.
   For square pixels, width × right.w must equal height × up.w. Both
   equal twice the focal length in pixels. Width and height are limited to
   8,192, and both arrays must fit device binding limits and the 128 MiB
   per-buffer command budget. Each 64-thread group handles up to 64 slots.
4. Bind the projected buffer to the soft particle pass. Set perspective,
   both planes, depth direction and extent to match the opaque scene.
   [The example scene](orrery.wgsl) intersects camera rays with world
   planes and writes perspective depth into the same stored attachment
   sampled by the particle pass. Configure near-plane fading independently
   from surface fading. End the opaque pass before reading its depth.

These are screen-aligned circular billboards. Their planes are parallel to
the camera right and up axes. For axial depth z the projected diameter is
world diameter × focal length / z. Each disc shares its center depth.
The kernel clears expired and clipped records before dividing by z. It
accepts both endpoints of the depth interval. Positive near fade multiplies
premultiplied RGBA by the clamped distance from the near plane divided by
the fade range. At the near plane itself this produces zero opacity.
Offscreen discs rely on raster clipping. Draw only the projected prefix.
Velocity and rotation remain world metadata. Use [optional stable ordering](ORDER.md) or
sort externally for translucent layers. Projection does no collision,
perspective streak expansion, orthographic scaling or transparency sorting.

## Reference and costs

The [checks](vesper_test.py) compare eight visible Chromium captures with
native color, world and projected buffers. They exercise dolly and yaw,
single steps and replay, near and far boundaries, behind-camera rejection,
a half-faded sentinel and complete expiry. At fixed time the world buffer
stays byte-identical across viewpoint and depth changes. The reference
integrates drag independently in float64 and projects the resulting GPU
world records separately to isolate projection error.

Measured peak absolute errors were 0.000011 world units in position,
0.000001 in axial depth, 0.000326 pixels in center coordinates and 0.000022
pixels in diameter. The independent floor ray test skips vane silhouettes
and composites particles over the captured bare floor. Soft fading changed
485 of 1,936 samples by more than one RGB code, peaking at 32 codes.
Both modes agreed with the CPU composite within one code. All eight host
pairs agreed within one code and both sets of GPU records matched exactly.

The sample owns 17 handles including five buffers totaling 65,680 bytes
and two 640 × 384 attachments totaling 2,949,120 bytes before padding.
Each ordinary step uploads 144 uniform bytes. A camera-only update uploads
112 bytes. One projection covers 509 slots in eight workgroups. Two
textures and all five persistent plus sixteen test readback buffers were
destroyed. The native test requires zero live handles after teardown.

On Linux x86-64 SwiftShader with Blood 0.0.25, wgpu-native 29.0.1.1 and
Chromium 156.0.8078.79, the median projection submission took 77.7 µs
native and 3.10 ms in Chromium. Maximum samples reached 265 µs and
6.70 ms respectively. These are 16 single-dispatch wall time samples
after one warmup with a moving camera. They include command preparation,
the 80-byte upload, submission and queue wait. They exclude simulation,
rendering and readback. Browser scheduling and queue round trips contribute
to these software results. Hardware GPU execution time is unmeasured.
