# Installed platform contract

Run `examples/platform-only/contract/run.sh` from the repository. It
packages the committed revision, installs and audits only
`platform_native` and `platform_web` with dependencies, and builds the
[standalone Blood consumer](app/main.blood) and the [browser probe](index.html)
outside the repository workspace. Use Blood 0.0.25 with native and WASM
toolchains, SDL2 headers, Xvfb, xauth, xwininfo, libXtst, Python Playwright
and Chromium. Set CHROMIUM to override /usr/bin/chromium.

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
