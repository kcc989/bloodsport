# Platform and input proof

Run from the repo root with Blood 0.0.25. The script stages six packages in
a temporary workspace so it also works before root workspace registration.

```sh
examples/platform-only/proof.sh test
examples/platform-only/proof.sh native
examples/platform-only/proof.sh web
```

Native needs Clang, SDL2 development headers and library (2.0.18 or later)
and a desktop display. Hold Space to change the window title, resize and
press Escape to print the final logical size. Linux X11 was tested in Xvfb.
The macOS link declaration is unverified. SDL owns the event queue during
this single-window proof. Use the main thread, close the handle once, and
limit titles to 255 UTF-8 bytes without embedded NULs. A failed open returns
`.None`. SDL event timestamps and `Host.now_ns()` share a millisecond clock
expressed in nanoseconds.

Web needs Clang with wasm32, wasm-ld and Python 3. Visit
http://127.0.0.1:8080/ while the command runs. Focus the canvas and use
Space and Escape. The JS application drains its own queue each frame and
calls the Blood WASM reducer for every key or blur event. The bridge maps
only Space and Escape. Browser timestamps use performance.now() in
nanoseconds. Resize and pointer coordinates use CSS pixels.

Optional checks with the web command running in another terminal use
Python Playwright with Chromium and Node 24. Set CHROMIUM for a system
browser and PORT in both terminals to override 8080.

```sh
python3 examples/platform-only/tests/browser.py
node examples/platform-only/tests/bench.mjs
```

The input package tracks one caller-selected scancode per Button. Read raw
events before reducing them when exact ordering matters. Reset edge counts
once per application frame. Blur releases held buttons. Headless playback
borrows a timestamp-ordered event slice and advances a caller-owned cursor
only through the supplied clock time. No simulation or rendering runs inside
the adapters.

Pointer support covers motion only. Capture, fullscreen, gamepads, touch,
file access, high-DPI framebuffer metrics and GPU presentation remain open.
See [reuse.json](reuse.json) for upstream paths, license and benchmark scope.
