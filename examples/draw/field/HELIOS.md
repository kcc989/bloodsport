# Helios · Light, selection and particles

![Helios with the ringed planet selected](evidence/helios-0.png)

Use the [gallery instructions](README.md) and open
http://127.0.0.1:8765/helios.html in a WebGPU browser. Click a planet to
light its visible rim or click the sky to clear it. The foreground ring
is independently opaque. Click its lower arc to see the selection clear.
**Point light** changes the light falling on the three planets while the
sun keeps its emission. **Bloom** changes the glow around bright details.

**Step** advances 125 ms of simulation. **Play** advances one such step
per update, waiting for the previous submission before scheduling more
work. On a slow device playback can run slower than wall time. Dragging
the timeline replays the seeded burst. Switch between **Depth sorted**,
**Source order** and **No particles** while paused. Reset returns to the
one-second view above. All artwork is original shader geometry.

| Lighting and emission without particles, outline or bloom | After 1.875 seconds |
|---|---|
| ![Lighting and emission](evidence/helios-7.png) | ![Settling particles](evidence/helios-8.png) |

## How to compose the passes

The [Blood application](helios.blood) creates and releases its own handles.
[Browser](helios.js) and [native](helios.c) hosts supply shader source
and the output view. One command packet covers each frame.

1. Upload the camera, style, light strength and grade before recording
   dispatches. Advance 500 caller-owned slots with [Vesper](VESPER.md).
   [Orrery](ORRERY.md) projects the result through the same perspective
   camera as the opaque scene. Sorted mode runs [stable ordering](ORDER.md)
   and produces indirect arguments. The direct mode skips ordering.
2. The [scene shader](helios.wgsl) intersects camera rays with spheres
   and a tilted ring. It combines a cool directional contribution, warm
   point illumination, specular highlights and emissive surfaces in linear
   RGB. It writes linear RGBA16Float, unblended RGBA8 object IDs and
   Depth32Float in **one** pass. Use
   `PassPipeline {shader:0,offscreen:true,hdr:true,dual:true,depth:true}`
   with distinct, equally sized targets. The second attachment stays
   RGBA8 when enabling HDR. Both hosts and the stream validator agree on
   these formats. Two HDR outputs and multisampled ID targets are unsupported.
3. [Selection](POND.md) reads stored depth and IDs and writes to a second
   HDR target. The outline stays inside the selected object and respects
   the nearer ring. The sample caches one ID readback on first click as
   only opaque geometry is pickable. Invalidate it after geometry, camera
   or resolution changes.
4. Load that target and composite the world discs with linear premultiplied
   source-over and a 0.38-unit soft intersection. They can cover the
   outline naturally. End the pass before sampling the result.
5. [Bloom](ORBIT.md) filters this combined radiance across three scales
   before applying exposure, Reinhard mapping and one sRGB transfer to
   the non-sRGB surface. Intensity zero makes the glow contribution zero.
   It leaves the filter passes running for comparison.

![Same frame without bloom](evidence/helios-3.png)

The [reuse record](../reuse.json) identifies the MIT Bloodshot sampler,
drag integrals, softened inverse-square point flux without IES or spot
cone, bloom filters and display transfer. The application supplies the
materials, geometry, pass order, pick policy and update loop.

## Reproduce with the source kit

Use the toolchain and WGPU_HOME described in [README](README.md). From
a committed checkout, the following installs just the gfx package and
command and shader adapters, and copies the example alongside that SDK.

```sh
stage=$(mktemp -d)
kit="$stage/gfx.tar.gz"
python3 scripts/sdk.py "$kit" --with-hosts
python3 scripts/sdk.py "$kit" --install "$stage/sdk" \
  --package gfx --gfx-adapter commands --gfx-adapter shaders
mkdir -p "$stage/project/examples/draw"
cp -R examples/draw/field "$stage/project/examples/draw/"
for d in packages vendor backends; do
  ln -s "../sdk/$d" "$stage/project/$d"
done
(
  cd "$stage/project"
  examples/draw/field/build.sh
  examples/draw/field/native.sh --helios
  python3 -m http.server 8765 --bind 127.0.0.1 --directory target/field/web
)
```

For automated verification run the full native script and
`python3 examples/draw/field/check.py` in the staged project in place of
the focused native run and server. The [Helios checks](helios_test.py)
use the same page, controls and pointer events as a manual run.

## Results and limits

An isolated source-kit installation passed Blood check, 66 tests, native
and WASM builds, the Helios native and Chromium checks and SDK audit.
On Linux x86-64 SwiftShader the ten visible canvas captures agreed exactly
with native RGB. Independent CPU bloom and display math differed by at
most one 8-bit code. Linear peak radiance reached 11.789. A sampled set
of 480 pairs of opaque and pre-bloom half-float texels matched across hosts.

* The selected rim changed 428 pre-bloom pixels, all on the visible
  ringed planet. The point light changed 2,579 opaque pixels on planets.
* At one second, bloom changed 21,734 displayed pixels by more than eight
  RGB codes in at least one channel. The linear inputs were identical.
* Sorting changed 71 displayed pixels above that threshold. The indirect
  count held at 492 during style edits, fell to 232 after 15 steps and
  reached zero at 24. The expired image matched the particle-free render.

The interactive graph uses 44 handles including 11 buffers (100,288
bytes) and nine textures (7,157,760 bytes before padding). The first pick
reads 983,040 bytes once. The test meter adds three handles including a
3,932,160-byte buffer. Both modes release all resources on exit.

The installed run used Blood 0.0.25, wgpu-native 29.0.1.1 and Chromium
156.0.8078.79. Median wall time for a sorted one-step frame was 127.2 ms
native and 114.3 ms in Chromium over nine samples after warmup. Timing
includes packet preparation, rendering and queue drain, excluding test
readback and display latency. These are software measurements. Hardware
throughput and real-time performance remain unverified.
