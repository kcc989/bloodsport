# Absolute confinement and relative mode

Run `examples/platform-only/pointer/run.sh --installed-check` on Linux
with Blood 0.0.25, SDL2 development headers, Xvfb, xauth, xwininfo, libXtst,
Python Playwright and Chromium. Omit the flag to test the working tree.
The script builds a separate application workspace and uses a disposable
X display and loopback HTTP server.

The [native Blood application](app/main.blood) owns all transitions. C
confines absolute motion to the current window, R requests relative capture,
M returns to a free menu and Escape closes. Release a previous mode before
requesting the next. Read the snapshot after draining host events. An
application can keep its own cursor visibility preference in every mode.
Focus loss, hiding, minimization, suspension and close release the grab.
The application must explicitly request it again. The whole-window SDL
mouse grab tracks resizing and does not request keyboard capture.

`platform_native.confine(window,true)` returns Applied if SDL reports the
grab, Busy if another owner or relative mode conflicts, Denied without focus,
Unsupported on focused dummy/offscreen drivers, Closed for a stale window,
or Failed on a failed state check. Use false to release. Driver and compositor
support varies. The X11 test moves the virtual cursor outside the window
and queries its actual root position before and after resizing, menu release,
focus loss and close.

On web, `host.confine(true)` returns −2 (Unsupported), false returns 1
(no grab to release), and detach makes either call return −4. Decode these
values with `platform.confinement_result`. Browser pointer capture tracks a
drag beyond the element. It cannot keep a visible cursor inside a canvas.
Choose a menu fallback or request relative lock in a trusted gesture.
The [browser application](index.html) uses a click to acquire pointer lock and
the WASM key binding for M to release. While exit is pending, the host
refuses reacquisition and suppresses old mouse movement. Wait for the
capture change before reading menu positions.

Chromium exercises actual pointer lock, relative events, resize and menu
release. An additional simulated delayed exit checks the race deterministically.
Relative deltas use host units. No unaccelerated input, physical latency or
other window-system behavior is asserted.
