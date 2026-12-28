# Desktop fullscreen ownership

Request fullscreen from an explicit application action. In Blood use
`platform_native.request_fullscreen(handle,true)`. In a browser call
`await host.requestFullscreen(true)` directly from a trusted gesture and
decode the returned code with `platform.fullscreen_result`.

| Code | Result | Caller response |
| --- | --- | --- |
| 1 | Applied | Drain events and sample metrics for the actual surface size. |
| 0 | Unsupported | Keep the windowed view. |
| −1 | Failed | Inspect the current state. Browser policy may deny entry. |
| −4 | Closed | Discard the stale handle. |
| −5 | Busy | Wait for a transition or explicitly release the previous owner. |

Pass false on the owner before requesting true on another view. Legacy
`fullscreen` calls report Busy and Closed as failure. The native adapter
checks current display indices for other live SDK windows on the same
output. It requests desktop fullscreen without changing the display mode.
It will not take over windows already fullscreen at creation, such as
a kiosk compositor's surfaces. Display indices can change. Recheck metrics
after hotplug. Avoid mixing direct SDL changes with the SDK on the same
window. Unobserved external exit and re-entry cannot be distinguished.

Browser attachments using the same host module serialize requests. An
existing fullscreen element blocks a competing entry. A fullscreenchange
away from the canvas drops ownership, so detaching the old host cannot
exit a subsequent external session on that canvas. Wait for a pending
transition to finish before retrying with a fresh gesture. Detach attempts
to release any owned session, including a late grant.

Run `examples/platform-only/fullscreen/run.sh --installed-check` on Linux
with Blood 0.0.25, SDL2 development files, Xvfb, xauth, Python Playwright
and Chromium. Omit the flag to check the working tree. Set `WESTON_CHECK=1`
for Weston 14 with X11 backend, pixman and kiosk shell inside a second
isolated X server. X11 checks window sizes, contention, restore, handoff
and close. Weston checks preservation of externally managed fullscreen.
Chromium uses real key gestures and two canvases plus a simulated delayed
grant and rejection. No physical monitor change or multi-display hardware
is exercised.
