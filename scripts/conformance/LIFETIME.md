# Resource lifetime checks

These checks run the existing [Signal Field](../../examples/draw/field)
application on Linux x86-64. They are separate from CI and the main
integration script. Both exercise the command adapter and application
cleanup. For actual device loss see [indexed recovery](README.md#indexed-draw-lists-and-recovery).

## Reproduce

Use the [graphics prerequisites](../../docs/VALIDATION.md#reproduce-the-manual-suite)
including WGPU_HOME, Clang 19, Playwright, Pillow and Chromium. Use a new
directory. The commands below use SwiftShader. The browser test starts its
own loopback server.

```sh
export PATH="$PWD/.tools/blood:$PATH"
export WGPU_HOME="$PWD/.tools/wgpu-v29.0.1.1"
export VK_ICD_FILENAMES=/usr/lib/chromium/vk_swiftshader_icd.json
proof=$(mktemp -d)
examples/draw/field/build.sh
timeout 420s python3 scripts/conformance/native_soak.py "$proof/native" --cycles 200
timeout 130s python3 scripts/conformance/soak.py target/field/web 90 "$proof/paired.json" \
  --native "$proof/native/report.json"
timeout 1900s python3 scripts/conformance/soak.py target/field/web 1800 "$proof/browser.json"
```

The browser duration accepts 1 through 3,600 seconds. A quick smoke check
can use 15 seconds. The report is updated periodically. A partial file is
not a pass. Require exit status zero and final elapsed time at least the
requested duration. A native run accepts 1 through 10,000 cycles. The
outer timeouts bound a stalled device or driver.

## Native

The harness builds the application's existing C entry point as a shared
library and calls it repeatedly from one Python process. Each call opens
a wgpu-native device, creates three generations of resources, rejects
stale operations, checks that the application reports zero live objects
after release and closes the context and device. The checker verifies
four 640×384 RGBA readbacks per cycle. A moved field must differ from the
initial image and survive both rebuilds unchanged.

Linux `/proc/self/statm` supplies resident bytes after the first cycle,
then every ten cycles and at the end. This includes Python, the Blood
library, allocator caches and driver memory mapped into this process.
It excludes allocations in other processes and can miss transient peaks.

## Browser

The test clicks the app's release and rebuild controls about once per
second and waits for submitted work. It requires eight live application
resources during drawing and zero after release. WebGPU instrumentation
tracks every buffer and texture created directly by the app, rejects
duplicate destroys and requires one submit, two buffers and one texture
per generation. Every thirtieth generation, plus the first and last,
the checker compares the visible PNG digest and records Chromium's
`performance.memory.usedJSHeapSize` in bytes. The optional `--native`
check also compares the decoded RGBA bytes to the initial native readback.

The browser counts explicit destruction requests. Its JavaScript heap
measurement excludes GPU memory, browser internals and most WASM storage.
Command table entries include objects with no explicit destroy method.
A zero live count cannot prove that a driver reclaimed every allocation.

## Comparing results

The browser keeps one WebGPU device throughout the run. The native test
reopens an offscreen device on every cycle. Both use CPU-based SwiftShader
in the recorded runs. Browser and native submission, caching and lifetime
rules differ. The two memory series measure different things and cannot be
subtracted to estimate GPU memory. Exact pixels are a property of this
fixture and software stack. No claim is made about hardware memory use,
presentation latency, native driver resets or other browser engines.

## Recorded observations

On Debian 13 x86-64 the [native run](evidence/native-cycles.json) and
[paired browser run](evidence/browser-paired.json) used application and host
sources at [967da34](https://github.com/kcc989/bloodsport/commit/967da34dff080c2ad14e7ed4e78b81fd13445775).
Native completed 200 cycles, 600 generations and 800 RGBA readbacks in
56.782 seconds. RSS was 63.81 MiB after the first cycle. From cycle 10
onward the samples ranged from 83.00 to 87.70 MiB and ended at 85.93 MiB.
The browser released 83 generations in 91.008 seconds. All four canvas
samples matched the native first frame byte for byte. A deliberately
incorrect reference caused a failure at the first sample.

A compatibility check at [6cd5431](https://github.com/kcc989/bloodsport/commit/6cd5431bb8dc6700da107eff64c6cdb0c79433b4)
also passed 20 native cycles and 27 browser generations with the updated
graphics hosts. Both browser runs used Chromium 156.0.8078.79.

The [30-minute browser run](evidence/browser-30min.json) used the earlier
application at [424493d](https://github.com/kcc989/bloodsport/commit/424493d55e7796bf01118bdd132d7398e50d330a)
in Chromium 156.0.8078.79. In 1,800.406 seconds it submitted 1,603 frames,
destroyed 3,206 buffers and 1,603 textures and returned to zero tracked
objects after each release. The 55 canvas samples shared the paired run's
PNG digest. Sampled JS heap ranged from 2,358,525 to 3,211,111 bytes and
ended at 2,697,453 bytes. This longer run checked PNG stability. Only the
paired run compared decoded pixels to native during execution.

To check the counters, sample sequence, durations and matching reference
digests in the saved reports without running graphics code, run the
following from the repository root. This checks the reported observations.
Only the live tests exercise cleanup between samples.

```sh
cd scripts/conformance
python3 check_lifetime.py evidence/native-cycles.json evidence/browser-paired.json evidence/browser-30min.json
```
