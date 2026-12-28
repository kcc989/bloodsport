# Launch

A browser application combining the platform event queue, Blood input edges,
a persistent Rapier world and the Bloodshot triangle pipeline. Press Space,
tap the canvas, click or press the first standard gamepad button to launch
after landing. Focus another control to pause. Return focus to resume.
Stop releases the scene, frame callback, input listeners and GPU resources.

## Run from the repository root

Use Blood 0.0.25, Clang and wasm-ld 19, Cargo and Rust with the
`wasm32-unknown-unknown` target installed. The example stages its web-only
linker manifest and the existing `packages/{gfx,input,physics}` members under
`target/interactive-platform`. No root workspace change is needed. The
additional host modules are `backends/platform-web/host.js` and
`backends/gfx-web/triangle.js`.

```sh
examples/interactive-platform/build.sh
node examples/interactive-platform/test.mjs
python3 -m http.server 8095 --bind 127.0.0.1 --directory target/interactive-platform/web
```

Open http://127.0.0.1:8095/ in a WebGPU browser. The optional Python test
starts its own loopback server and needs Playwright, Pillow and Chromium
(default /usr/bin/chromium, override with CHROMIUM).

```sh
python3 examples/interactive-platform/check_web.py
```

This test uses software WebGPU for canvas pixel checks after keyboard input,
pause, resize, resume and emulated touch. Two synthetic persisted page
transitions exercise the page cache lifecycle. Destroying the real software
device exercises the loss handler, which stops the scene and reports a
reload instruction. Reloading starts another scene. The Node test exercises two
identical 210-tick recordings, zero-size suspension, invalid lengths and
repeated cleanup. See [reuse.json](reuse.json) for benchmark scope.

## Application contract

The browser owns animation frames, focus, event order, allocation and
elapsed time. It chooses 60 Hz fixed steps, drops elapsed time beyond eight
steps per frame and resets fractional time on focus changes. The Blood
application controls the floor, ball, launch velocity and rendering. Its
triangle represents the ball center. The ball starts at 2 m above the floor.
At rest the triangle base is 90% of the canvas height. Launch sets vertical
velocity to 6.8 m/s when the center is below 0.30 m.

The version 1.0 ABI uses trusted, disjoint, little-endian wasm32 slices with
32-bit element counts. Allocate 80 bytes aligned to 16 through blood_alloc.
Zero the first two u32 slots before open. These hold opaque world and body
IDs for the application through close. Offset 16 holds a 64-byte gfx.Triangle.
No pointer crosses into the independent solver instance. Every call borrows
storage synchronously. Refresh typed views after calls and free through
blood_free after close. The key reducer consumes a nanosecond u64 timestamp
and returns held and press bits. Open, frame and close return 1 on success,
0 on suspended frame, −1 for invalid arguments or lifecycle, −2 for short
storage, and −3 on backend failure. Treat backend failure as terminal because
simulation can have advanced. Only read a submitted triangle on success.

## Native Linux presentation

The same scene.blood builds as a shared library with a generated C header.
The SDL host requests a surface-compatible adapter, encodes the existing
Bloodshot triangle pass directly into the acquired wgpu texture and presents
it. Space, primary click, touch or standard controller A launches. Blur pauses,
resize redraws the paused state, Escape or window close exits.

Use Clang 19, SDL2 development headers (2.26+ for pixel sizes), Linux
window-system headers, a Vulkan driver, and the [pinned wgpu-native
29.0.1.1 archive](../draw/README.md#native-offscreen-check). The host uses
that version's synchronous adapter and device callbacks. From the repo root:

```sh
export WGPU_HOME=/absolute/path/to/wgpu
SDL_VIDEODRIVER=x11 examples/interactive-platform/native.sh
```

The optional [surface bridge](../../backends/platform-native/surface.h)
accepts the platform window ID and a borrowed instance. The graphics caller owns
the returned surface. Release it before closing the SDL window. Any pass
compatible with the configured surface format can use the acquired view.
Only the resident triangle pass has been exercised here. Wayland is
untested in this scene. Press R to rebuild the renderer while preserving
the simulation and input. A lost surface requests one such rebuild and
retries the same frame. Timeout retries on a later frame. Outdated and
suboptimal surfaces request reconfiguration. A failed present or second
loss stops the example. The X11 test drives the explicit R path. It does
not force a driver failure or verify physical device recovery.

For an isolated X11 test, use a dedicated Xvfb with XTest, xwininfo, Pillow,
and a Vulkan ICD that supports X11 presentation. The test sends keyboard,
pointer and focus events to that display. Never point it at a shared session.

```sh
xvfb-run -a -s "-screen 0 1024x768x24" sh -c 'LAUNCH_XVFB=$DISPLAY python3 examples/interactive-platform/check_x11.py'
```

The test reads screen pixels, including motion after each launch, a stable
paused image, and resize to 512×320. It verifies window destruction and
successful process exit. Testing used Xvfb 21.1.16 and Mesa 25.0.7 llvmpipe
software Vulkan. Hardware GPU timings remain unmeasured.

For deterministic comparison without opening an SDL window, build both
libraries and replay the same ordered input trace. This requires Python
Playwright and Chromium but no WebGPU adapter or wgpu-native installation.

```sh
examples/interactive-platform/build.sh
examples/interactive-platform/native.sh --library
python3 examples/interactive-platform/compare.py
```

The comparison checks held and press bits and all 64 triangle bytes at
300 fixed ticks. It covers tied key transitions, repeated down and blur.
This is a regression check for this build and scenario only.

### Two native windows

Run `SDL_VIDEODRIVER=x11 examples/interactive-platform/native.sh --pair`.
Each window owns a separate scene, solver world, GPU device and surface.
Space launches only in the focused window. Escape closes that window.
The remaining scene continues until its own window closes. This fixture
prioritizes independent lifetimes over sharing GPU memory. Run the Xvfb
check above with `--pair` appended to check_x11.py inside the quoted command
to verify both surfaces, focus transfer and continued input after one closes.
