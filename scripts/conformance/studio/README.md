# Afterglow

![Browser viewer at the top of the early jump](evidence/studio.png)

Build an editable project outside the SDK repository. A running character
crosses a stage lit by two lamps. Choose an early jump, late jump or
uninterrupted run. Listen for the landing and watch the lit ring expand.
The sample owns every input, movement decision and render pass.

## Run on Linux x86-64

Install the [Linux build tools](../../../docs/VALIDATION.md#reproduce-the-manual-suite),
including Clang and LLD 19, Rust with the `wasm32-unknown-unknown` target,
the Vulkan loader and Chromium. Use a Python environment with Pillow,
NumPy and Playwright. SDL, npm and the full manual suite are optional.
From a checkout, choose a **new directory outside it**.

```sh
python3 -m pip install Pillow==13.0.0 numpy==2.3.5 playwright==1.62.0
scripts/conformance/studio/install.sh ../my-studio
```

The [launcher](install.sh) installs checksum-pinned Blood 0.0.25 and
wgpu-native 29.0.1.1 if absent. Set `WGPU_HOME` for an existing native
installation or `CHROMIUM` for a browser outside `/usr/bin/chromium`.
The first build fetches Cargo dependencies and the hash-checked
[CC0 KayKit Knight](../../../examples/rig-view/CHARACTER.md) by Kay Lousberg.
It uses the rig viewer's [pinned importer](../../../examples/rig-view/knight.py)
to combine six parts, extract the atlas and retain Running_A. A cached
`target/Knight.glb` works too. The source assets stay outside Git.

Inspect `../my-studio/report.json`, `native-1.png`, `browser-1.png` and
`impact.wav`. The tester stops the temporary browser and server. To try
the controls, serve just the web directory.

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory ../my-studio/web
```

Open http://127.0.0.1:8000/ with WebGPU enabled. Click **Replay** to start
Web Audio. Switch to **Late** to hear the impact move to the right.
Select **No jump** for a silent pass. Scrub tick 28 and compare the
outline at zero and two pixels. The native executable writes offscreen
captures and a PCM block. It opens no physical output device.

## Change the application

Stop the server. Keep your Python environment and set the tool paths
in the editing shell. Adjust the paths for an existing installation.

```sh
export PATH="$PWD/.tools/blood:/usr/lib/llvm-19/bin:$PATH"
export WGPU_HOME=${WGPU_HOME:-"$PWD/.tools/wgpu-v29.0.1.1"}
cd ../my-studio
python3 rebuild.py
python3 check.py
```

Select a Vulkan ICD if necessary. The launcher defaults to
`/usr/lib/chromium/vk_swiftshader_icd.json` when available.
To edit the sun, change `vec3f(3.,1.52,.46)` in `web/scene.wgsl` to
`vec3f(.24,2.5,1.3)` and run only `python3 check.py`. Both hosts will
use the new color. This command regenerates the reference outputs.
For a movement change, edit `app/motion.blood`, rebuild and update the
assertions in `check.py` for the intended landing ticks.

## Capability boundaries

| Selected root | Application choice |
| --- | --- |
| `assets` | [Model preparation](model.blood) loads the staged GLB at node 50 and samples the raw atlas once per vertex per pose. |
| `animation` | Sample 41 joints and skin 3,716 vertices on the CPU at 60 Hz. Retain 48 poses and 12,444 indices in one 2,903,664-byte GPU upload. |
| `input` | [Motion](motion.blood) converts jump edges into a 120-tick tape. The browser can change and replay that tape. |
| `physics` | Set the velocity of one ball over a fixed box. Only first contact after takeoff schedules the impact. |
| `bloodsport.audio` | Pan a short application-generated noise impact at the measured landing position. Browser playback uses a 48 kHz stereo buffer. |
| `gfx` | Select the stronger of two local lights. [Render](render.blood) into linear RGBA16Float and depth, apply the SDK contour to another HDR target, tone map and use the Bloodshot-derived display transfer once. |

Only `commands` and `outline` are installed as graphics adapters.
`bloodshot` and `audio` are the transitive package dependencies. The
[manifest](package.blood) allows physics FFI and grants the audio dependency
its filesystem capability. No ECS, controller, scene registry, SDL or
audio device adapter is required. The SDK archive and install lock are
local evaluation artifacts. Check `sdk/sdk.lock.json` for the exact revision,
graph, notices and host sources. The staged GLB and RGBA are covered by
[sources.sha256](sources.sha256). Keep the application shaders editable.

## Limits and evidence

The running clip continues while airborne. The body is a collision proxy
and the stage shadow is analytic. This example uses nearest vertex
colors and an application shader for direct light. It does not demonstrate
per-fragment material maps, foot contacts, continuous live simulation or
HDR monitor output. Crossing the light selection boundary can change
the tint abruptly. Playback samples wall time and can skip display frames.
See [Footwork](../steps) for multiple clips and planted marker tests.

The [checker](check.py) compares all 1,440 motion values and 9,600 audio
samples, including the actual buffer scheduled by Web Audio. It checks
the muted path, a later landing and reset. It compares six native and
browser renders at ticks 3, 28, 44 and 92 plus two edits at tick 28.
The native and browser hosts release 12 command resources. The browser
test also balances device, buffer and texture creation against destruction,
checks the WASM allocation list and waits for the audio context to close.

### Reproduced at [05abe24](https://github.com/kcc989/bloodsport/commit/05abe24444511d2eaf3805bfd66ba51dec58d7d6)

Compare the [native](evidence/native-1.png) and [browser](evidence/browser-1.png)
frames with the [machine-readable report](evidence/report.json).
The 768 × 512 pairs agreed within one RGB8 level. Disabling ink changed
2,589 pixels by over eight levels in at least one channel. Raising exposure
from 100% to 225% changed 390,971. Landings occurred at ticks 44 and 84,
and the selected lamp changed at tick 60. Motion and impact samples
matched exactly. Changing the sun in the separate shader exercise changed
15,556 pixels on both hosts without changing motion or sound.

| Single run, milliseconds | Linux Vulkan | Chromium WebGPU |
| --- | ---: | ---: |
| GLB import and 48 CPU poses | 23.70 | 149.90 |
| Whole 120-tick simulation including impact generation | 0.64 | 18.40 |
| Six individual draws, minimum to maximum | 47.63–266.65 | 93.70–833.90 |

Both used SwiftShader on the CPU. The draw intervals include command
generation, submission and waiting for queue completion, excluding
readback. Browser draws follow a refresh. Native draws include first use.
The host was also building Glider and checking the graphics gallery.
The high browser outlier was the landing capture. This run cannot
establish an isolated GPU cost, a stable frame rate or hardware performance.
