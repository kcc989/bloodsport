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
[Browser](helios.js) and [native](native/helios.blood) hosts supply shader source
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
   Changing only the intensity reuses the stored filter pyramid.

![Same frame without bloom](evidence/helios-3.png)

The [reuse record](../reuse.json) identifies the MIT Bloodshot sampler,
drag integrals, softened inverse-square point flux without IES or spot
cone, bloom filters and display transfer. The application supplies the
materials, geometry, pass order, pick policy and update loop.

## Reproduce with the source kit

Use the [Linux prerequisites](README.md) with Blood on PATH, shasum and
an absolute WGPU_HOME. From the repository root, the following Bash commands
create a separate SDK and application. The installation needs the command
hosts and shader bundle. The bundle includes the pinned Bloodshot particle
sources for the extraction check. There is no lit or animation dependency.

```bash
set -e -o pipefail
stage=$(mktemp -d)
kit="$stage/bloodsport.tar.gz"
export FIELD_SDK="$stage/field"
selection=(--package gfx --gfx-adapter commands --gfx-adapter shaders)
tools/cli/bloodsport kit "$kit" --with-hosts
tools/cli/bloodsport kit "$kit" --install "$FIELD_SDK" "${selection[@]}"
tools/cli/bloodsport kit "$kit" --audit "$FIELD_SDK" "${selection[@]}" >"$stage/before"
mkdir -p "$stage/project/examples/draw"
cp -R examples/draw/field "$stage/project/examples/draw/"
(
  cd "$stage/project"
  examples/draw/field/build.sh
  examples/draw/field/native.sh --helios | tee target/helios.log
  python3 examples/draw/field/helios_report.py target/helios.log
  python3 examples/draw/field/check.py --helios
)
tools/cli/bloodsport kit "$kit" --audit "$FIELD_SDK" "${selection[@]}" >"$stage/after"
cmp "$stage/before" "$stage/after"
python3 -m http.server 8765 --bind 127.0.0.1 --directory "$stage/project/target/field/web"
```

Open [Helios](http://127.0.0.1:8765/helios.html). The native and browser
checks above are paired for SwiftShader. For hardware measurements follow
[the physical adapter instructions](#repeat-on-a-physical-adapter).
Keep FIELD_SDK set for both build and native commands. Unset it to use
checkout sources again. The optional SDL window examples need the
platform_native package too. [Stride](stride/README.md) has a separate
build and asset requirements.

For all 15 pages, omit `--helios` from both native and browser commands
and skip `helios_report.py`, which expects one adapter log. The [Helios checks](helios_test.py) use the actual page, controls
and pointer events in both modes.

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

## Retain work between frames

The sphere intersections, stellar background and lighting depend on the
camera, geometry and light. They were recalculated even when only the
particle time changed. The application now explicitly selects a packet
based on the inputs that changed. All routes use the same 44 persistent
handles, without allocating additional cache textures.

| Change | Blood phase | Render passes | Compute passes | Queue uploads |
|---|---:|---:|---:|---:|
| Full redraw with one sorted step | 1 | 9 | 3 | 256 B |
| One sorted step with opaque targets retained | 4 | 8 | 3 | 96 B |
| Only bloom intensity changed | 5 | 1 | 0 | 16 B |

The table excludes reseeding. Chromium tests instrument actual WebGPU
commands. After initial setup or device replacement, submit phase 1 with
reset before using the other phases. Rebuild the opaque pass for any
camera, geometry, light or fixed uniform change. Phase 4 reuses its stored
HDR color, depth and ID textures and four uniforms. It still runs the
outline into a fresh color attachment before blending, so old particles
do not accumulate. Phase 5 reuses the composed HDR source and all bloom
levels. A change to threshold or knee would require filtering again.
Use `helios.html?full` to force the reference route on every control edit.

The browser pauses and frees host resources after device loss. Reloading
creates a fresh device and graph. The check exercises this path with
`GPUDevice.destroy()` and a new page. This tests explicit destruction,
without simulating every driver failure. The two-output HDR scene
requires WebGPU and reports missing capabilities or shader downloads.
The normal page skips the optional meter shader. For a skinned example
with selectable CPU deformation see [rig-view](../../rig-view/README.md).

## Installed kit measurements

One Linux x86-64 run using Blood 0.0.25 and SwiftShader on both hosts
gave these wall times in milliseconds. Cells show median / p95.

| Host | Full step | Retain opaque scene | Intensity edit only |
| --- | ---: | ---: | ---: |
| wgpu-native 29.0.1.1 | 91.85 / 177.40 | 35.82 / 54.00 | 4.61 / 10.45 |
| Chromium 156 | 137.00 / 296.25 | 77.55 / 154.75 | 17.90 / 46.32 |

Each host alternated the order of paired full and retained steps from
matching particle poses. One warmup preceded 12 samples per column.
The intensity edit leaves the simulation paused. Timing includes packet
preparation, submission and queue completion. It excludes setup,
reseeding, readback and display latency. The interpolated p95 is sensitive
to individual samples on this shared CPU. Physical GPU performance
remains unmeasured.

## Repeat on a physical adapter

On Linux use the normal field prerequisites and hardware driver. From
the repository root in Bash run the following after setting WGPU_HOME.

```sh
set -o pipefail
unset VK_ICD_FILENAMES VK_DRIVER_FILES BS_ALLOW_NONCOMPLIANT
examples/draw/field/build.sh
examples/draw/field/native.sh --helios | tee target/helios.log
python3 examples/draw/field/helios_report.py target/helios.log --require-hardware
python3 -m http.server 8765 --bind 127.0.0.1 --directory target/field/web
```

The [report](helios_report.py) compares the saved full and retained frames
and the grade-only result byte for byte. It rejects CPU, unknown and
recognized software adapters when the flag is present. Without the flag it
also reports software results. Run it immediately after capture, keeping
the log and images from the same run.

In the hardware browser, open
http://127.0.0.1:8765/helios.html?measure in a foreground tab. Wait for
the controls to unlock and inspect `window.profile` in DevTools for adapter
metadata and p50/p95 wall milliseconds. Keep `window.timings` for the raw
samples. Confirm the active GPU in the browser's GPU diagnostics. Treat
fallback, software or unidentified devices separately. The automated
Chromium conformance runner explicitly selects SwiftShader.
