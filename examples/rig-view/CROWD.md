# Profile 50 and 200 animated characters on an installed SDK

This headless comparison runs the [moving crowd](MOVING.md) through
Blood and the installed lit adapter. It compares one local palette per
actor with sharing exact clip phases. Both paths use identical geometry,
materials, shadows and draw order. The 50-actor case has no duplicate
poses and acts as a control.

## Physical GPU recipe

Use Linux with Vulkan or arm64 macOS 15+ with Xcode command line tools.
Put Blood 0.0.25, LLVM Clang 19 with C23 embed support, Python 3 with
NumPy and Pillow, and shasum on PATH. Point WGPU_HOME at the matching
[wgpu-native 29.0.1.1 release](https://github.com/gfx-rs/wgpu-native/releases/tag/v29.0.1.1)
containing include and lib. The script runs without SDL or a browser.

From a committed checkout, create an isolated application directory.
If you already have the lit hosts, animation, assets and gfx installed,
set RIG_SDK to that absolute directory and omit both sdk.py commands.

```bash
set -e
work=$(mktemp -d)
export RIG_SDK="$work/kit"
export WGPU_HOME=/absolute/path/to/wgpu-native
python3 scripts/sdk.py "$work/kit.tar.gz" --with-hosts
python3 scripts/sdk.py "$work/kit.tar.gz" --install "$RIG_SDK" \
  --package gfx --package animation --package assets --gfx-adapter lit
mkdir -p "$work/app/examples/skin"
cp -R examples/rig-view "$work/app/examples/"
cp examples/skin/fixture.py "$work/app/examples/skin/"
cd "$work/app"
unset VK_ICD_FILENAMES VK_DRIVER_FILES BS_ALLOW_NONCOMPLIANT RIG_NO_TIMESTAMPS
examples/rig-view/crowd.sh --require-hardware
```

The [converter](knight.py) retrieves the pinned [CC0 KayKit Knight](CHARACTER.md)
and checks its SHA-256. For offline use put that exact Knight.glb in the
application's target directory first. Keep the temporary directory to
retain the results. The build checks installed file hashes before compiling.

Check the exit status first. Successful runs publish `crowd.log` and
`crowd.json` in `target/rig-view` on Linux or `target/rig-view-metal` on
macOS. Save those files before a new successful run replaces them.

**Hardware mode checks the adapter after capture.** It uses the default
wgpu adapter and rejects CPU, unknown and recognized software devices.
Verify the adapter name and type independently. An integrated or discrete
device may still lack timestamp queries. The report then includes only
host measurements and marks pass times unavailable.

A rejected run leaves earlier results unchanged. Use the printed
`crowd-run.*` log path to inspect a software fallback without repeating
the render. For example, from the application directory run the following
with the exact path from the failure message.

```bash
python3 examples/rig-view/crowd_report.py target/rig-view/crowd-run.EXAMPLE --allow-software
```

To allow a software run from the outset use `crowd.sh --allow-software`.
Set `RIG_NO_TIMESTAMPS=1` to test the host-only path on a capable device.

## Reading a report

Each population runs 22 advancing ticks (11 clip frames apart) with both
paths, alternating order. Readback checks all 44 image pairs byte for byte
and requires consecutive images to change. The first two pairs per size warm
the pipelines. Each result uses 20 samples. p50 is the median and p95 is
the 19th sorted observation.

* `prepare` covers CPU visibility, pose packing and placements. `upload`
  includes encoder creation and host queue writes. `record` measures
  encoding of compute and render passes.
* `completion` measures elapsed wall time from preparation through submission
  and queue drain, including query resolution when enabled. It excludes
  initial loading, bounds baking, query mapping, pixel readback and display.
  This serial measurement cannot predict display FPS.
* `skin`, `shadow` and `camera` use timestamp pairs written at pass
  boundaries. `timestampQuery` is enabled, unsupported or disabled. Missing
  queries produce null GPU timings. A nonpositive device interval makes
  that stage unavailable for the affected group. Stage percentiles are
  independent and should not be added.
* Resolution is 384×216 with a 512² shadow map. Each character has 3,716
  vertices, 4,148 triangles, 41 joints and two position morphs. The
  200-actor shared case skins 120 poses and writes 240,496 bytes instead
  of 398,576. Both paths draw 200 actors into each view. Sharing applies
  only to identical deformation inputs with different translations.

## Linux software conformance

With Playwright, Chromium at /usr/bin/chromium and the Linux prerequisites
above, run the following in the repository. Use a SwiftShader Vulkan ICD
for native to reproduce the browser comparison on the same implementation.

```bash
export VK_ICD_FILENAMES=/usr/lib/chromium/vk_swiftshader_icd.json
examples/rig-view/check_kit.sh --crowd
```

This installs and audits a fresh kit, runs the native profiler and checks
the first four poses per count in both browser paths. It compares visible
canvas RGB with native, monitors WebGPU resource creation and destruction,
then exercises the interactive controls. The native report, raw log and
browser rows are copied to target/rig-view. The browser check explicitly
selects SwiftShader. The hardware recipe above does not require cross-driver
pixel equality.

## Recorded software results

[Raw native log](evidence/crowd.txt) from the isolated Linux x86-64 run
on SwiftShader Device (Subzero) using Blood 0.0.25 and wgpu-native
29.0.1.1. The timer reported 1 ns per tick. These pass timestamps describe
software execution on a shared CPU. To regenerate the JSON report run
`python3 examples/rig-view/crowd_report.py examples/rig-view/evidence/crowd.txt --allow-software`.

| Actors | Poses | Sharing | Skin p50 ms | Shadow p50 ms | Camera p50 ms | Completion p50 ms | Completion p95 ms |
| ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 50 | 50 | Off | 39.50 | 38.63 | 58.96 | 128.41 | 230.90 |
| 50 | 50 | On | 42.59 | 28.20 | 65.01 | 140.98 | 209.09 |
| 200 | 200 | Off | 202.45 | 254.37 | 284.72 | 721.88 | 1679.32 |
| 200 | 120 | On | 118.02 | 216.10 | 287.67 | 668.58 | 1265.05 |

The 200-actor run reduced skin work. Camera and shadow work still account
for most of the measured time. With 50 actors, the control shows no
reduction in work and a slower shared median. Scheduling variation was
large. These timings do not establish a hardware speedup.

The installed kit passed 159 Blood tests and its final audit. Native
images matched in all 44 pairs with queries enabled and again with
queries explicitly disabled. The latter run reported null pass times.
The unsupported status was tested with a log fixture. Hardware-only
reporting rejected SwiftShader. Chromium 156 matched the tested native
frames within one RGB level. Nine tracked buffers, three textures, a
query set and one device fell to zero on page close. These counts cover
explicit WebGPU destruction, without measuring driver allocations.
The headless arm64 Mach-O profiler and Blood dylib cross-linked on Linux.
Physical Vulkan and Metal runs remain pending.
