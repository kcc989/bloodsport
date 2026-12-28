# Probe

![Probe measuring the depth interval through a rotated box](probe.png)

Move the pointer to cast a ray. Drag or press the arrow keys with the
canvas focused to rotate the box. Reset restores the original view.
The readout gives entry and exit **depth** in view units along −Z.

## Run from a checkout

After [bootstrap](../../README.md), on Linux x86-64 with Clang 19,
LLD and Python 3.10+ run

```sh
examples/probe/build.sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory target/probe/web
```

Open http://127.0.0.1:8000/ with a browser that supports WebAssembly.
The host draws with Canvas 2D. WebGPU and a native display are optional.
With Playwright and Chromium installed, run `python3 examples/probe/check.py`
from the repository root. The check opens its own temporary loopback
server, verifies visible pixels and compares six browser frames against
the same native Linux library through ctypes. The per-component tolerance
is 0.0002 for pixel coordinates and depths. The native proof is headless.

## Reuse the application

The [build script](build.sh) creates a new workspace outside the checkout,
packs the committed SDK and installs only `bs_math` and `input`. It copies
the [application](main.blood) and [manifest](package.blood) from the working
tree so local application changes are immediately testable. There is no
solver, graphics runtime, ECS or film host in this workspace. The browser
owns the event handlers, camera angle, pointer capture and draw order.
Blood decodes motion, applies the model and projection matrices, inverts the
model transform and intersects the local ray with a box.

The application ABI is 1.0. Check `probe_abi() >> 16` before use.
`probe_frame` borrows caller storage for at least 18 float32 values and
takes the motion tag 3, logical 640×480 pointer coordinates and yaw in
radians. A zero return means ignore the buffer. On success it writes
eight XY pairs then the depth interval. Return 1 means a miss and zero
depths, return 2 a hit. The output is synchronous and never retained.
See `target/probe/probe.h` for the native signature.
