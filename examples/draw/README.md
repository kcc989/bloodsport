# One Bloodshot triangle

See the [graphics gallery](GALLERY.md) for playable examples, selective installations and measurement limits.

See [Signal field](field/README.md) for Blood command batches, caller-authored WGSL compute and render passes, and resource lifetimes.

Run from the repository root after `scripts/bootstrap.sh`. The build checks and tests
an isolated two-package Blood workspace. Use Clang 19, LLD and Blood 0.0.25.

```sh
examples/draw/build.sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory target/draw/web
```

Open http://127.0.0.1:8765 in a WebGPU browser and move the pointer. The example
uses one device pixel per CSS pixel. The host supplies frame opportunities and
pointer events. The application's Blood function chooses the geometry, color,
and whether to submit. A zero extent suspends drawing. A missing adapter or
lost device stops the demo with a message. Reload to recreate the device.

## Native offscreen check

The native library is [bgpu 0.1.4](https://github.com/Joseluk/bgpu/tree/v0.1.4)
(MIT), a Blood port of wgpu. It has the C interface and library name of
wgpu-native 29.0.1.1. `scripts/bgpu.sh` compiles it from commit
`b8861d39cbf95a7ef74e9306b3cf249878486115` with the bootstrapped Blood, on
Linux x86-64 or a Mac with Apple silicon. This external dependency is not
redistributed.

```sh
scripts/bgpu.sh
WGPU_HOME="$PWD/.tools/bgpu-v0.1.4" examples/draw/build.sh
```

This also builds the same application as a native shared library, checks a
suspended frame and two different input positions, and writes tightly packed
640×400 RGBA8 frames to `target/draw/{center,moved}.rgba`. The blocking
readback belongs only to the capture program. The native backend borrows
the device, queue, encoder and texture view. Keep one pass per in-flight
encoding and submit the encoder before the next write to that slot. Close
each pass in place, without copying its owning struct. The browser target
owns its buffers and canvas configuration and borrows the device. Closing
either pass twice is safe. Both hosts copy one 64-byte record at submission.
Neither host retains Blood pointers.

## Reproduce the evidence

```sh
python3 examples/draw/check_web.py
node examples/draw/bench.mjs
```

The optional test uses Playwright 1.62.0, Pillow 13.0.0 and Linux
`/usr/bin/chromium` with software Vulkan flags for the local fixture.
It drives pointer movement through the browser, checks canvas pixels,
resizes the viewport and tests closed and short-buffer rejection.
The PNGs below come from the WebGPU canvas via `toDataURL()`. The test
also checks the presented page at both pointer positions. Leave the Vulkan
surface enabled. With Chromium 156 and SwiftShader, disabling it produced
a black page even when the canvas readback was correct. See the
[full page](evidence/center-page.png) and [indexed mesh](../mesh/README.md).

![Initial canvas](evidence/center.png)
![After moving the pointer left](evidence/moved.png)

Both captures matched the corresponding native RGBA bytes on SwiftShader.
A hardware GPU, native window, blending, compute, resource
registry and interactive GPU frame budgets remain untested or unimplemented.
The [ledger](reuse.json) records the pinned shader, native setup, capability
audit and CPU-only benchmark. The benchmark excludes GPU work and readback.
