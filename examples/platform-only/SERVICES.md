# Choosing platform services

Open only the effects your application needs. See the standalone
[Blood example](services/main.blood) and [browser controls](index.html).

| Operation | Native host | Browser host | Headless |
| --- | --- | --- | --- |
| Window, events and time | `Host`, app-owned handle and poll loop | `attach(canvas, callback)`, rAF | Inject ordered events and clock observations |
| Display, cursor and fullscreen | Check SDL control results and monitor status | Current screen, gesture-gated controls and lock change events | No display |
| Keyboard and text | `poll_any`, or `poll_entry` for commits | Physical keys on canvas and `attachText` on an app-owned field | BSIR for physical events |
| Controllers | `controllers` and routed events | `pollPads` then `controllers`, standard mapping only | Assign logical slots and replay |
| Clipboard | Separate `Clipboard` effect on a live focused window | Secure context, explicit trusted action, asynchronous Clipboard API | Caller-owned byte slices |
| Local asset reads | Separate `AssetFiles`, explicit rooted token, [Windows cross-link only](WINDOWS-FILES.md) | App-selected File, capped reads or staged chunks | Supply application bytes |
| [Export](../platform-runner/EXPORT.md) | Linux create-only save and separate existing-file replacement | Gesture-triggered Save As, explicit replacement or download | Caller-owned bounded buffer |

## Run the clipboard example

From the repository root, `examples/platform-only/proof.sh services` builds
the standalone `platform_services` package in a temporary workspace.
Focus its window. C replaces the clipboard with the sample BS ✓. P checks
whether the clipboard matches. Escape closes the window. The application
never copies or checks text on startup. A successful copy can replace
existing clipboard contents. Persistence after exit depends on the system
clipboard manager.

For the web sample run `examples/platform-only/proof.sh web` and visit
http://127.0.0.1:8080. Use **Copy BS ✓** and **Check for sample in clipboard**.
The browser may prompt. Declining leaves the input probe usable.
No clipboard text is written to BSIR, logged, transmitted, or displayed by
these examples. They inspect at most 1,024 UTF-8 bytes.

## Contract

* Grant `platform_native.Clipboard` separately from `platform_native.Host`.
  Call `copy_text(handle, bytes)` or `paste_text(handle, mut dst)` on
  the main thread. The SDL adapter checks window liveness and focus.
  Clipboard ownership transfers may block, so keep calls out of frame polling.
* In JS construct `attachClipboard()` separately. `access()` reports method
  presence only. Call `read(event, capacity)` or `write(event, text)`
  synchronously during a trusted click or nonrepeating keydown in a
  focused secure document with transient user activation. Await the
  result. The browser controls permission. A second concurrent request
  returns Busy. Close on teardown. Blur, hiding the page, freeze or closing the
  adapter invalidates pending results. A frozen or parked page cannot
  start requests. Resuming does not replay them. Closing cannot reverse an OS write.
* Text must be UTF-8 without embedded NUL, at most 65,536 bytes. The
  limit bounds delivered bytes. SDL and browsers may materialize larger
  values internally before this check. Empty text is valid. The system
  may normalize line endings. The example checks a single line.
* Only `platform.ClipResult.Ready` permits reading the indicated prefix.
  NeedBytes reports a short buffer without a partial paste. If retrying,
  obtain a new gesture and revalidate the result. Contents can change.
  Decode the browser status with `platform.clip_result`. Nonnegative
  status is the used byte count. Codes −1, −2, −4, −5, −6, −7 and −9
  mean Failed, Invalid, Denied, Closed, Unsupported, Busy and TooLarge.
  A short buffer is encoded as −16 minus the required length. Copy the
  returned bytes into fresh WASM memory after awaiting, then use
  `bs_web_clip_text` for Blood validation.
* `headless.copy_text` and `headless.paste_text` use caller-provided storage
  and length. Fake writes leave prior content intact on failure.

## Verification and scope

`examples/platform-only/check-headless.sh --x11` exercises the native
example via XTest inside private Xvfb, and the browser controls via an
isolated Chromium context with loopback-only clipboard grants. It also
checks denied or synthetic requests, over-capacity content, concurrent
reads and disposal. The Linux SDL round trip uses a single process.
Hardware clipboard managers, OS-specific dialogs, inter-app transfer,
Windows and macOS clipboard runtime behavior remain unverified.

Bloodshot's pinned UI host declarations in
`src/vendor/ui/ui_host_abi_gen.h` and `src/vendor/ui/win/ui_win.h` use
host-owned UTF-8 clipboard transfers. They require the UI runtime.
The SDK uses the existing SDL2 and DOM hosts directly and imports no UI
runtime or additional upstream code. See [provenance](reuse.json).
