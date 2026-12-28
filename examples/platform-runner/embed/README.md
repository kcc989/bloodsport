# Embed Pulse twice

Run `examples/platform-runner/embed/run.sh --web` on Linux. Visit the printed
loopback address. Focus the left canvas and press K. Focus the right and
press J. Each color reflects the key state and press count. Unmount K,
play in J, then mount K again. K has a fresh input log and J retains its
state. Remount after the 256-event log fills.

The two views share one instance of the existing [Pulse bridge](../external/bridge)
and [Blood model](../external/model). Each mount allocates its own config,
recording and output. The application controls the frame loop. Neither
the host nor a remount replaces the canvas element.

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
before submitting again. See below for a WebGPU
device replacement example.

## Repeat the lifecycle probe

Run `examples/platform-runner/embed/run.sh --installed-check` with Blood
0.0.25, a C compiler, SDL2 headers, Playwright and Chromium with software
WebGL, WEBGL_lose_context and software WebGPU. Omit the flag for working tree sources.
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

## Recreate a WebGPU device

Open `/?gpu` on the same server. Each Pulse instance borrows the same
WASM module and owns an independent device, canvas configuration and
[indexed draw list](../../../backends/gfx-web/list.js). Press K on the
left view. To simulate loss from the browser console on this page only, run

```js
document.querySelector("canvas").getContext("webgpu").getConfiguration().device.destroy()
```

The left counter changes to `lost`. Press J on the right view and then
click **Retry K**. The left triangle returns with the previous press count.
The input log stays attached during recovery. Unmounting discards that log.

[The application](gpu.js) starts one attempt per mount. Only an explicit
retry starts another attempt. A missing adapter or context yields
`unsupported`, a rejected request or renderer error yields `failed`, and
`state().detail` gives the reason. Retry returns false when busy, ready or
closed. A retry requests a fresh adapter and rebuilds pipelines, buffers,
material and depth storage. Each asynchronous completion checks its
generation before publishing. A late request destroys its own device.
A late draw list can close its leases without touching the new owner's
canvas. Only the active mount configures or unconfigures that canvas.

The installed check selects `gfx` with `--gfx-adapter indexed`. Chromium
with SwiftShader rendered eight destroy/retry/remount cycles. The probe
checks triangle and background pixels on both canvases and resolves one
delayed device request after remount. It counted 20 devices, at most
three live including the delayed request, and zero tracked devices,
buffers or depth textures at teardown. Page listeners returned to 13
after collection and WASM memory stayed at 1,114,112 bytes. These counts
measure explicit API lifetimes. They do not measure driver allocations.
Device destruction simulates loss. The native SDL probe covers window
replacement only. Physical GPU faults and native GPU recovery are untested.

## Cooperatively pause two views

Open `/cooperate.html`. Start each canvas with **Resume** or **Resume
with audio**, focus K or J, then pause one view. The peer continues.
Both start paused. Canvas blur releases input. Window blur, a hidden
document, freeze and pagehide also pause presentation and audio.
Foreground and focus events never grant permission to resume.

[The page adapter](cooperate.js) owns one pending startup and at most
one queued animation callback per view. The Blood Pulse clock runs at
4 and 3 Hz respectively. Each explicit resume rebases the clock so the
next callback renders immediately without replaying background time.
Pause records a release for any held key, gates further input, cancels
the pending frame and retains the canvas and bounded Pulse log. A ticket
rejects delayed frames and closes late audio streams. Wait for a pending
attempt to settle before retrying. Reload after the 256-event log fills.

Each optional browser audio route owns one AudioContext and uses the SDK
AudioWorklet stream with 1,024 silent stereo frames. Pause closes the
stream and requests suspension. Close releases the context. Use a trusted
button for audio startup. Unavailable audio leaves the view paused with
a diagnostic. Plain Resume skips audio. A shared graph would instead
need per-view routing and an application-level owner.

[The SDL fixture](cooperate.c) uses one shared output queue. Its policy
pauses a view on SDL focus loss and resets the queue only when the last
active view pauses. Background broadcasts reach both windows. Synthetic
events and dummy video/audio exercise 16 transitions and stale frame
checks. No physical output or audible latency is measured.

The installed Chromium probe uses real keyboard events and AudioWorklet
streams, synthetic visibility and freeze/resume notifications, and a
delayed test stream for the startup race. Eight audio resumes returned
the page listener count to its baseline of 87 after collection. The
probe also invokes an obsolete animation callback after another resume.
This does not exercise OS background throttling or mobile suspension.

## Mixed lifecycle soak

For the contract, embedding check and soak in one command, use the
[installed suite](../../platform-only/contract/README.md#installed-suite).

Run from the repository root with the installed-check prerequisites
above, Linux procfs, Xvfb and xauth. These commands use a freshly
installed, audited SDK and disposable read-only files. They require no
user data, desktop or external service.

```sh
SOAK_CYCLES=4 examples/platform-runner/embed/run.sh --installed-soak
examples/platform-runner/embed/run.sh --installed-soak
```

The default runs 256 cycles. Set SOAK_CYCLES from 1 to 4096 for a
different duration. Keep this opt-in test out of the quick CI path.
One persistent SDL process on private X11 and one Chromium page each keep
a peer view alive while replacing the other. Every cycle processes 12
press/release pairs through the Pulse model, attempts 24 paired frames,
resizes the view, cancels a staged read and checks all 164,001 bytes of
a restarted transfer through EOF. The hosts run concurrently at their
own rates. Input is injected into these fixtures only.

* Linux uses SDL software window surfaces and hotplugs a virtual game
  controller each cycle. It rejects traversal and retired transfer and
  window handles. File descriptor and thread counts after teardown
  must match the first warm cycle at each sample.
* Chromium uses a Playwright-selected File, real FileReader and WebGPU
  SwiftShader. It checks the byte budget, overlapping reads, cancellation,
  stale frames, device recreation after deliberate destroy, and peer
  submission after teardown. At checkpoints only the peer allocation
  and device may remain. WASM linear memory must stay at its initial
  size and collected listener counts must return to baseline on close.

A frame here means an application iteration with two successful
submissions. Extra peer-only draws during handoff are excluded. This
measures API lifetimes and observable counts. No physical GPU fault,
presentation timing, total heap or driver memory bound is inferred.

### Delayed reloads

The [soak bridge](reload/reload.blood) reuses the standalone
[tuning validator](../../platform-only/transfer/tuning/tuning.blood)
and platform.ReloadState. Its ticket source and two accepted bytes
belong to the application and outlive every disposable view.

Each cycle rejects a malformed color file. The app delivers a valid
result after cancellation and resize (plus device recreation in Chromium)
while a newer request is pending. Only the newer ticket can change the blue channel. A second
cancelled result is delivered after the next mount or during final
drain. The tests intentionally delay delivery at fixed frame boundaries,
independent of disk speed. They read actual SDL surface and WebGPU canvas
pixels to confirm the last accepted color survives until publication.

| Check | Linux X11 | Chromium |
| --- | --- | --- |
| Capability | Require SDL controller support before attaching a virtual device | Require FileReader and WebGPU, simulate an unavailable adapter and explicitly retry |
| Selected files | Private rooted worker reads | Playwright-selected File snapshots |
| Cancellation | One held worker until the next mount | One deferred FileReader result until the next mount |
| Rendering | Resize software window surfaces | Resize and recreate the indexed target on a new SwiftShader device |

A cancelled reload ticket revokes publication only. The caller must
still collect the result and release the transport. The separate large
stream exercises transport cancellation. The browser uses four selected
snapshots and never assumes that a File follows subsequent disk edits.

In one installed run (183.6 seconds for both hosts together), each host
completed 6,144 paired frames over 256 cycles, published 256 revisions
and rejected 512 stale deliveries. Linux held 10 descriptors and two
threads at warm checkpoints and returned to nine and one after drain.
Chromium released all 513 devices, returned to 26 listeners and held
WASM memory at 1,114,112 bytes. These counts describe this fixture.
