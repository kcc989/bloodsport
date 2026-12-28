# Embed Pulse twice

Run `examples/platform-runner/embed/run.sh --web` on Linux. Visit the printed
loopback address. Focus the left canvas and press K. Focus the right and
press J. Each color reflects the key state and press count. Unmount K,
play in J, then mount K again. K has a fresh input log and J retains its
state. Remount after the 256-event log fills.

The two views share one instance of the existing [Pulse bridge](../external/bridge)
and [Blood model](../external/model). Each mount allocates its own config,
recording and output. The application controls the frame loop. Neither
the host nor a remount replaces the canvas or the renderer's context.

## Integrate the browser host

Use `attach(canvas,onEvent,null,{manageSize:false})` for a renderer that
already owns CSS and backing dimensions. Resize events still arrive. For
host sizing, omit that option. The default matches backing size to CSS
pixels. With a logical config the host also sets inline dimensions and
optionally scales to device pixels. On detach it restores configured
properties only while they still match the host's last writes. An outside
write of an identical value cannot be distinguished. Changing backing size
resets canvas pixels. Use renderer-owned sizing to retain rendered content.

The host rejects duplicate live attachments on one canvas within the
same imported module. Use one copy of host.js per document. Initial focus
can be delivered synchronously. A throwing initial callback unwinds the
mount. Register application listeners using `{signal:host.signal}` and call
`host()` before freeing per-view state. The signal aborts on detach.
Promises and scheduled frames still need an explicit stale-result check.

[The adapter](app.js) pairs that signal with an application generation.
A real WebGL loss event invalidates pending frames. Restoration advances
the generation again. The sample draws with clear operations only. A
renderer with shaders or buffers must recreate those resources itself
before submitting again. This tests WebGL context recovery, not WebGPU
device replacement or physical device loss.

## Repeat the lifecycle probe

Run `examples/platform-runner/embed/run.sh --installed-check` with Blood
0.0.25, a C compiler, SDL2 headers, Playwright and Chromium with software
WebGL and WEBGL_lose_context. Omit the flag for working tree sources.
The test uses loopback and a disposable headless browser. It drives the
interactive page as well as an instrumented mount sequence.

On the initial installed run, 100 remounts plus the two starting views
and one rejected duplicate produced 103 explicit WASM allocations and
103 frees. Peak tracked bytes were 24,720 including the failed mount.
Linear memory stayed at 1,114,112 bytes. The fixture counted 2,388
signal-scoped registrations across all test phases, zero remaining
registrations and zero active ResizeObservers. Chromium reported 13 page
listeners before and after collection. Absolute counts vary by runtime.
These checks cover application buffers and registrations, not total heap
or graphics memory. A separate SDL dummy probe routes 64 synthetic key
events to a surviving window while closing and replacing its peer.
