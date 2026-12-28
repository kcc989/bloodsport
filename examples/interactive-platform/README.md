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
pause, resize, resume and emulated touch. The Node test exercises two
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
