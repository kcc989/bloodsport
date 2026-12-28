# Installed platform contract

Run `examples/platform-only/contract/run.sh` from the repository. It
packages the committed revision, installs and audits only
`platform_native` and `platform_web` with dependencies, and builds the
[standalone Blood consumer](app/main.blood) and the [browser probe](index.html)
outside the repository workspace. Use Blood 0.0.25 with native and WASM
toolchains, SDL2 development files (2.0.18+), Xvfb, xauth, xwininfo, libXtst, Python Playwright
and Chromium. Set CHROMIUM to override /usr/bin/chromium.

## Installed suite

From a clean checkout on Linux x86-64, one command runs the contract,
the [standalone starter](../../platform-runner/external/README.md#start-from-a-host-archive),
and the [embedding checks and lifecycle soak](../../platform-runner/embed/README.md).
Add Git, Bash, a C compiler and Chromium with SwiftShader
WebGPU and AudioWorklet support to the prerequisites above. Use a disposable
development environment. The probes create private X servers and temporary
workspaces, serve local fixtures on loopback and enable experimental GPU
flags only in the test browser.

```sh
examples/platform-runner/embed/run.sh --installed-all
```

To check just the starter, run
`examples/platform-runner/external/check-installed.sh`. Its integration
test needs a writable temporary filesystem supporting Linux anonymous
temporary files. The live app itself needs no save grant. Run
`./run.sh live` in the staged app or `./run.sh web` and choose **Use K4**.
See [Pulse first run](../../platform-runner/external/README.md#first-run)
for controls and Chromium touch emulation.
Use `./run.sh record pulse.cfg "$PWD/session.bsic"` for an optional
new recording and `./run.sh replay pulse.cfg session.bsic` to replay it.

Set `SOAK_CYCLES=4` for a short pass. The default is 256. Each stage
builds and audits its own kit from Git HEAD and uses examples from the
working tree. Keep the checkout fixed. Require exit zero and the final
revision line. The launchers clear PYTHONOPTIMIZE so Python checks run.

| Capability | Linux SDL2 | Chromium WASM |
| --- | --- | --- |
| Input | XTest keys on Xvfb, injected text and pointer events, virtual controller hotplug | Playwright keys, text, pointer and wheel, simulated controller |
| Starter | K4 record and replay, J6 live without an output target, missing SDL driver | K4 download and replay, J6 with both save routes disabled, unavailable FileReader |
| Mobile and pause | Injected SDL touch, virtual pad removal and Space auto-repeat, resize and refocus | Touch emulation, rotation, simulated pad loss and denial, explicit pause and replay on Linux |
| Windows and audio | Independent window IDs, dummy audio queue and explicit resume | Independent canvases, listener teardown and AudioWorklet handoff |
| Local data | Rooted reads, revoke, conflict and replacement cases in private directories | Selected File snapshots, gesture refusal and simulated permission or commit errors |
| Reload | Delayed reads, stale ticket rejection and SDL surface pixels | Delayed reads, adapter refusal, explicit WebGPU retry and canvas pixels |

Applications own the loop, focus policy, device retry and publication.
The suite provides no evidence about physical peripherals, audible output,
a real GPU fault or presentation latency.

### Other platform checks

Run these independently when changing a particular host binding. They are
outside `--installed-all`. Use Python Playwright and the prerequisites
above. The viewport check also uses Pillow.

| Command from the checkout | Sources | What it exercises |
| --- | --- | --- |
| `examples/platform-only/pointer/run.sh --installed-check` | Audited kit | X11 confinement, Chromium lock, blur and focus emulation |
| `examples/platform-only/fullscreen/run.sh --installed-check` | Audited kit | X11 fullscreen ownership and Chromium grant races |
| `examples/platform-only/pair/run.sh --installed-check` | Audited kit | Dummy SDL contacts and Chromium gesture replay |
| `examples/platform-only/transfer/check.sh --installed-check` | Audited kit | Rooted reads, partial edits, polling and Chromium file snapshots |
| `examples/platform-only/viewport/run.sh check` | Working tree | Private X11 windows and Chromium scale, text and delayed drag parity |
| `examples/platform-runner/run.sh check` | Working tree | X11 and Chromium profiles, replay, virtual devices and selected saves |

The kit audit compares installed files against a fresh selection from
the same archive. Start with a trusted checkout and compiler. The audit
does not establish publisher identity or cover app code staged from the
working tree. For example, altering the installed `backends/platform-web/host.js`
must fail the audit even if the example still builds.

Python probes use assertions and reject direct `-O` or `-OO` execution
before touching a display or writing fixtures. Use the shell launchers
to run with an inherited PYTHONOPTIMIZE setting. Never set the private
display markers yourself. XTest injects input on the marked display.

### Reference run

At [main 5293430](https://github.com/kcc989/bloodsport/commit/5293430ec156ef6b2f0819d76158f39929bd029b)
the full `--installed-all` command passed 70 contract tests, 75 starter
tests and 67 tests in each embedding stage. The counts overlap. A
recording downloaded in Chromium touch emulation replayed as two presses
and two releases through both the native and headless commands. The
post-build SDK audit passed and the developer's J6 binding stayed intact.

The full soak took 162.2 seconds with Blood 0.0.25, SDL 2.32.4,
Playwright 1.62.0 and Chromium 156.0.8078.79. Each host ran 6,144 paired
frames and rejected 512 stale results. Linux drained to nine descriptors
and one thread. Chromium released 513 of 513 devices and returned to 26
listeners. Compare within-run baselines because absolute counts depend
on the environment.

### Native device smoke

Use the [desktop probe](../DESKTOP.md) separately on a logged-in desktop.
On Linux or Apple Silicon, set the documented SDL and wgpu-native paths
and run `examples/platform-only/check-desktop.sh --interactive`. On Windows
use [the local PowerShell probe](../DESKTOP.md#windows). Resize the blue
window, press and release Space and confirm it brightens. Require the
completion line after at least 120 presents and teardown.

Windows x64 and macOS arm64 have separate cross-link evidence only.
DLL loading, NTFS behavior, Cocoa events, Retina scaling, Metal and actual
presentation on those targets remain unverified by this Linux suite.

## Select physical keys

```js
import {attach, scancode} from "./host.js";
const code = scancode("ShiftLeft"); // 225
const detach = attach(canvas, receive, null, {
  keyCodes: ["ShiftLeft", "Digit1", "KeyQ"]
});
// On shutdown
detach();
```

Use a focusable canvas. Only selected keys on the focused canvas are
delivered and have their default action prevented. The array replaces
the defaults and is copied at attachment. An empty list opts out.
Omitting keyCodes preserves A–Z, Space, Escape and arrows. Keep Tab
available for focus navigation unless the app supplies an alternative.
The browser or OS may reserve shortcuts regardless of selection.

`scancode(code)` maps physical KeyboardEvent.code strings to SDL2
scancodes. It returns null for unmapped names. The map includes letters,
digits, common punctuation, editing and navigation keys, F1–F24, left
and right modifiers and common numpad keys. Unsupported names in
keyCodes reject the mount before listeners are registered. Use text
input for layout-dependent characters. The app owns action mapping,
focus policy, repeated key handling and event consumption.

## Observe actual results

| Operation | SDL Blood API | Browser attachment |
| --- | --- | --- |
| Display | monitor(handle, -1) | monitor(-1) returns a seven-word snapshot on success. Enumeration by index is unsupported. |
| Surface | metrics(handle) | metrics() returns twelve words or null after detach. |
| Fullscreen | request_fullscreen(handle, enabled) | await requestFullscreen(enabled) and decode with platform.fullscreen_result |
| Cursor | hide_cursor(handle, hidden), restore_cursor(handle) | hideCursor(hidden), restoreCursor() and platform_web.control |
| Confinement | confine(handle, enabled) | confine(true) is unsupported. Decode with platform.confinement_result. |
| Controllers | controllers(handle, mut ids) | pollPads() while focused, then controllers(ids) and platform.controller_result |

Flags indicate host routes. Check each operation independently. For
example, controller status -2 means unsupported, -3 denied, -4 closed and
0 an empty snapshot. Browser control arguments are booleans. A malformed
cursor or confinement request returns -1 without changing the view.
Use explicit user gestures for privileged requests.

The Linux probe uses XTest on a disposable X11 server. Chromium drives
the same nine press/release pairs through the installed WASM reducer.
The probe substitutes missing and denied browser services locally. It
does not drive physical devices. Windows x64 and macOS arm64 have
cross-link checks only in this run. Runtime conformance on those targets
is unverified. See [desktop checks](../DESKTOP.md) for reproduction.

## Separate physical bindings from text

A synthetic AZERTY-style event carries physical Q and logical “a”.
SDL_SCANCODE_Q and KeyboardEvent.code KeyQ both produce wire code 20
even when keysym.sym or KeyboardEvent.key says “a”. Bind a physical
profile to 20. For text, use platform_native.text_input and poll_entry,
or attachText on a focused text control. Neither physical code nor
logical key label can reconstruct composed text.

The [SDL fixture](events.c) injects a UTF-8 commit, retries a short buffer
at the same timestamp and verifies that disabling text stops delivery.
The [browser fixture](events.js) inserts the same “aé” with Playwright,
cancels synthetic preedit on freeze, rejects the late composition end and
checks that changing the field to password blocks delivery. No installed
keyboard layout or physical IME is assumed.

The probes compare left/right button presses followed by left/right
releases at logical point (32,24). DOM Pointer Events report intermediate
button changes as moves. The host now emits the corresponding button
edge as well as motion. Cancellation or lost capture releases tracked
mouse buttons. Blur remains a bulk input reset. Wheel values are signed
1/256 units with positive Y down. Retain the tag to distinguish browser
pixels, lines and pages from SDL steps. Ctrl-wheel stays with the browser.

SDL virtual and simulated standard browser controllers exercise axis
zero at -32767 and left shoulder at button 4. The browser probe revokes
access while held and checks for removal plus denied status. No physical
controller, hardware timing or Windows/macOS runtime is covered.

## Test file and clipboard authority

The [browser grant probe](grants.js) uses a real Chromium FileReader,
trusted button clicks, synthetic drop and freeze events, and controlled
clipboard, picker and writer implementations. It checks refusal without
a gesture, cancellation during permission and staging, and both outcomes
of a submitted close. No OS clipboard or file dialog is used. The SDL
probe runs only on the disposable Xvfb display and uses its clipboard.
The existing Linux [save tests](../tests/export.c) run inside a fresh
temporary directory on a filesystem supporting anonymous temporary files
and atomic exchange.

The host does not import drops automatically. SDL frees unhandled dropped
paths and text. On the web, the application decides whether to prevent
default navigation, takes a File from the drop event synchronously and
passes it to readSelected with a byte cap and optional AbortSignal. This
allows reading that snapshot only. To export bytes or use the clipboard,
request a separate trusted click or nonrepeating keydown. See the
[services guide](../SERVICES.md) and [export contract](../../platform-runner/EXPORT.md).
