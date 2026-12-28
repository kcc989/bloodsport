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

## Visibility and external owners

`platform_native.hide_cursor(window,true)` sets a window's hidden preference.
False requests a visible cursor. SDL has one process-wide visibility switch,
so the host applies only the focused window's preference. Unfocused requests
are deferred, including when only one SDK window exists. Call
`platform_native.restore_cursor(window)` to drop that preference. A future
focus gain then leaves the ambient visibility alone. On blur, suspension
or close the host restores the value seen when it acquired the cursor
unless another caller has since changed it. Read the pointer snapshot for
the window's preference. Relative capture may temporarily hide the cursor.

For a browser attachment use `host.hideCursor(true)` for none,
`host.hideCursor(false)` for auto and `host.restoreCursor()` to release
the inline override. The host preserves the prior inline value and priority
at the time of the first write. A conflicting stylesheet that prevents
the requested visibility returns −1 and rolls back the override. Detach
does not replace a later external inline cursor. Neither host adopts a
relative lock that was already held externally.

Visibility comparisons cannot distinguish another caller writing the same
value, or a change and reversal between observations. Use one attachment
per canvas and coordinate simultaneous ownership changes in the app.

The same check exercises two SDK windows and an external SDL client in
Xvfb. It also tests two canvas preferences, a simulated scale change,
CSS priority, an untrusted gesture and an externally acquired browser
pointer lock. These tests observe SDL and browser state, not the physical
cursor's appearance.
