# Platform and input proof

See [caller-polled tuning reload](transfer/) for native and browser file changes.

See [desktop smoke checks](DESKTOP.md) for Windows x64, macOS arm64 and Linux.

See [viewport mapping](viewport/) for aspect fitting, display scaling and pointer hit tests.

See [input pressure, drain policies and replay measurements](BURSTS.md).

See [recording preflight](../../packages/input/COMPATIBILITY.md) and the [external application guide](../../packages/platform/EXTERNAL.md).

See [wheel and multi-touch playback](GESTURES.md) for sampling, new BSIR tags and mobile viewport diagnostics.

See the [platform service matrix and clipboard example](SERVICES.md).

Run from the repo root with Blood 0.0.25. The script stages the platform packages and a nested input playback fixture in
a temporary workspace. The foundation registry uses `packages/input`,
`packages/platform`, `backends/headless`, `backends/platform-native`,
`backends/platform-web` and `examples/platform-only`.

```sh
examples/platform-only/proof.sh test
examples/platform-only/proof.sh native
examples/platform-only/proof.sh web
```

Native needs Clang, SDL2 development headers and library (2.0.18 or later)
and a desktop display. Hold Space or J+K to change the window title, resize and
press Escape to print the final logical size. Linux X11 was tested in Xvfb.
The macOS link declaration is unverified. SDL owns the event queue during
this proof. Use the main thread, close the handle once, and
limit titles to 255 UTF-8 bytes without embedded NULs. A failed open returns
`.None`. SDL event timestamps and `Host.now_ns()` share a millisecond clock
expressed in nanoseconds.

Web needs Clang with wasm32, wasm-ld and Python 3. Visit
http://127.0.0.1:8080/ while the command runs. Focus the canvas and use
Space and Escape. The JS application drains its own queue each frame and
calls the Blood WASM reducer for every key or blur event. The bridge maps
Space, Escape, arrows and A–Z by default. See the [installed host contract](contract/README.md)
for explicit physical key selection and capability results. Browser timestamps use performance.now() in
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

## Application-defined actions

The native, browser and replay probes all map Space or J+K to action 1.
Hold the chord and add Space before releasing J. The action remains down
until the last active binding releases. Recording preserves the raw events,
so the same file can be interpreted with another binding table.

```blood
let action = input.Action { id: 1 }
let bindings: [input.Binding; 2] = [input.key_binding(1, 44), input.key_chord(1, 13, 14)]
bindings[1].context = 7
if !input.map_action(mut action, mut bindings, 7, event) { return false }
```

Use an independent table for each logical input stream. Call map_action
once per action per event and inspect held, presses, releases and changed_ns.
Equal timestamps follow call order. A backward timestamp returns false and
leaves state unchanged. Context zero is global. Other contexts track held
controls while inactive. Call select_context with the current timestamp
when switching without a new event. This can press or release an action.
Call reset_action after consuming edges. Recreate bindings when rebinding.

Bindings accept key codes, mouse buttons, specific touch contacts and
controller buttons or signed axis thresholds. Positive thresholds match
values at or above the limit. Negative thresholds match at or below it.
Zero disables the axis. Device removal releases its triggers. Blur or
close releases all. No mapper allocates a global device or action table.

For JavaScript, bs_web_keys accepts three scancodes (single, chord first,
chord second), the prior three-bit state, kind, code and nanosecond BigInt.
Pass the low three output bits into the next call. Bits 3, 4 and 5 are held,
pressed and released. A negative result rejects an invalid state or kind.

## Host contract

`input.decode` and the JS `Kind` constants share integer tags. Tags 1–7 are
key down/up, absolute motion, blur, focus, resize and close. Tag 8 carries
relative motion. Mouse buttons (9/10) use one-based left, middle, right.
Touch down/move/up (11–13) use logical pixels in a/b and contact ID in device.
Controller axis (14) uses stick axis 0–3 and value −32767 to 32767. Buttons
(15/16) use Web standard indices. Added/removed (17/18) use session-local
device IDs. SDL opens up to eight controllers. Browser pad samples include
triggers as buttons, SDL triggers are omitted. Polling cannot observe edges
that occur entirely between gamepad samples. Release local state on blur or
disconnect. Equal timestamps retain FIFO order. Call `headless.ordered` on
recordings before replay.

On SDL click to toggle relative mode. The application calls
`platform_native.capture` and checks its return. Query `devices(handle)` for
controller subsystem and touch availability. In the browser press L to
request lock during user activation and U to release it. Tag 19 reports
actual lock state (1/0) or failure (−1). The function returned by `attach`
provides capture, release and pollPads methods. Call it to detach. Pass
the JS capabilities to `platform_web.devices` to refine the portable baseline.
API presence does not guarantee permission or a connected device.

Read `platform_native.pointer_state(handle)` after draining events. In a web
app pass the integer from `host.pointerState()` to `platform.pointer_state`.
Bit 0 is the cursor hiding preference, bit 1 is an active relative grab,
bit 2 is a pending browser acquisition or release, and bit 3 indicates
absolute window confinement. The last three modes are mutually exclusive.
See [pointer modes](pointer/README.md) for SDL mouse-only confinement,
browser fallback and menu transitions. A detached host returns −1, which
decodes to None. Capture can hide a normally visible cursor temporarily.
Use the snapshot to recover the preference after release.

Call `host.capture(event)` directly inside a trusted canvas handler. An
omitted event retains the original browser permission checks. Observe
tag 19 to confirm the result. Duplicate pending requests are refused.
Release or blur cancels pending intent, even across refocus. A late grant
is released without reporting an active grab. Detach also handles late
promise resolution. On older void-returning implementations, wait for
grant or error before detaching if a request is still pending. Browser
lock is document-wide. Use one attachment per canvas and serialize requests
across canvases. Touch pointer capture for drags is separate.

```sh
node examples/platform-only/tests/pads.mjs
clang examples/platform-only/tests/controller.c -lSDL2 -o /tmp/test-controller
SDL_VIDEODRIVER=dummy /tmp/test-controller
```

Controller tests use SDL virtual devices and synthetic browser samples.
The browser proof exercises Chromium pointer lock and emulated touch.
Display and permission checks are host-specific. See the individual probes below.
See [reuse.json](reuse.json) for upstream paths, license and benchmark scope.

## Display controls

With the canvas or SDL window focused, press F to toggle fullscreen or H
to hide/show the cursor. Pointer lock also hides the cursor. Use
`platform_native.restore_cursor(handle)` or `host.restoreCursor()` to drop
a visibility override. Closing the host preserves later external changes.
See [cursor ownership](pointer/README.md#visibility-and-external-owners). Browser fullscreen requests require
user activation and may be denied. SDL requests desktop fullscreen without
changing monitor resolution.

Use `platform_native.devices(handle)` or pass the JS `capabilities(canvas)`
flags to `platform_web.runtime` to check which controls can be requested.
`platform_native.fullscreen` and `platform_native.hide_cursor` return a
`platform.Control` result. On web, await `host.fullscreen(enabled)` or call
`host.hideCursor(hidden)` and decode the result with `platform_web.control`.
Applied means the request succeeded. Read current state after asynchronous
display changes.

Use `platform_native.request_fullscreen` or `host.requestFullscreen` for
explicit ownership conflicts. See the [two-window handoff](fullscreen/README.md)
for the failure codes and how to avoid changing a compositor-owned window.

`platform_native.metrics(handle)` returns an optional `platform.Surface`.
Browser `host.metrics()` returns the same input to `platform.surface` as an
Int32Array, or null after detach. The twelve words are monitor index, count,
monitor width and height, refresh Hz, logical width and height, framebuffer
width and height, focus, fullscreen and cursor hidden. Flags are 0 or 1.
Browser monitor size is in CSS pixels. Its backing size is the actual canvas
size, independent of the device pixel ratio. Monitor enumeration and refresh
are unavailable in this browser adapter, so index is −1 and count and Hz
are zero. SDL reports the current monitor and mode. The index can change
when displays are reconfigured. Framebuffer dimensions are zero when
minimized or when built with SDL headers older than 2.26.

## Window ownership

`platform_native.create(platform.WindowConfig { width: 640, height: 400 })`
opens a resizable window. Set `high_dpi` to request native backing scale.
`platform_native.open` remains available. Pass matching width, height and
high_dpi preferences as the optional third argument of browser `attach` to
set initial CSS size and backing scale. Browser resize policy stays in CSS.
Without a config the caller owns layout. The display snapshot reports the
actual backing size. Call detach for every canvas.

On the main thread poll `platform_native.poll_any()` and use
`platform_native.belongs(item, handle)` to dispatch `item.event`. Opaque
platform IDs differ from SDL IDs. C consumers borrow the underlying window
through `bs_window_borrow` only until close. Release the GPU surface before
the window. The host owns SDL polling and supports up to 16 simultaneous
windows. Quit and controller connections are broadcast. Controller state
targets keyboard focus, with a single-window fallback for headless tests.
Relative mode belongs to one focused window and releases on blur or close.
The host shuts down SDL subsystems on final close.

Per-window poll preserves other windows' records. Each queue holds 512
events. When any queue fills, polling stops fetching SDL events until a
queued item is drained. Prefer poll_any for FIFO order and to avoid blocking
on an unattended window. SDL's own finite OS queue can overflow if the
application stops pumping. Closing discards that window's remaining events.

## Portable smoke test

Run `examples/platform-only/check-native.sh` for the SDL dummy controller,
multi-window ownership and Blood tests. Add `--window` for the actual native
probe. On a macOS ARM64 desktop use Blood 0.0.25, Clang from the developer
tools, and SDL2 2.26+ from Homebrew. Set SDL_PREFIX to a custom SDL2 prefix
if needed. The script uses a temporary compiler wrapper to locate headers
and libraries. From a logged-in desktop session run

```sh
SDL_VIDEODRIVER=cocoa examples/platform-only/check-native.sh --window
```

Expect Space to change the title, F and H to toggle fullscreen and cursor,
a click to capture, switching applications to release capture, and Escape
to report the resized logical dimensions. Linux x86-64 was tested. This probe,
Cocoa events and Retina scaling remain unverified on macOS. The optional
[wgpu surface bridge](../rig-view/README.md#apple-silicon-build) has a
cross-linked Metal path alongside X11 and Wayland.

## Pacing and transferable input

The native probe owns a `platform.frame_slot(120)` and calls
`platform.schedule(mut slot, now_ns, focused, 50000000u64)` after draining
input. Active waits target the next strictly future deadline. Inactive
windows use the application's 50 ms poll budget. The demo starts a fresh
epoch on blur even if it regains focus during the same drain. The period
count includes missed active deadlines. The host chooses when to sleep.
The browser example uses requestAnimationFrame and skips suspended input.
Rates outside 1–1000 Hz or backward samples return None. This helper leaves
simulation policy to the application.

Run `examples/platform-only/proof.sh web` and choose **Record input** on the
local page. Focus stays on the canvas. Press and release Space or try a rapid
tap. **Save recording** downloads input.bsir. Capture is opt-in and local.
This fixture records canvas keys including repeats, pointer events, gamepad
samples, focus and resize. It saves the valid prefix on stop or after 65,536
events. Review recordings before sharing. To play the saved file and inspect
the mapped action transitions on logical channel 1, run

```sh
examples/platform-only/proof.sh replay < ~/Downloads/input.bsir
```

The independent native Blood consumer under `examples/platform-only/replay`
reads up to 16 MiB from stdin. It validates the whole file before playback
and advances a fake clock through recorded times without sleeping. To test
the transfer with the local server running and Playwright installed, run
`CHROMIUM=/usr/bin/chromium python3 examples/platform-only/tests/transfer.py`.
This drives Chromium, downloads the actual WASM output, checks the native
result and rejects a truncated file.

### BSIR version 1.0

All fields are little-endian. The 16-byte header consists of ASCII BSIR,
u32 version 0x00010000, u32 event count and a reserved zero u32. Every
32-byte event stores u64 time in nanoseconds relative to recording start,
u64 device, u32 application-defined source, u32 input tag, i32 a and i32 b.
Assign stable channel numbers instead of transient window handles. Times
must be nondecreasing. File order breaks ties. Integers stay full precision
through WASM BigInt arguments. Only write the used byte prefix.

Call `input.begin_recording` on caller-owned bytes. `input.record` returns
the updated length or zero without changing the buffer on failure. Call
`input.recording_count` on received bytes before using `input.recorded` or
`headless.poll_recorded`. Keep bytes immutable through playback. The web
bridge negotiates version 1.0 with `bs_web_record_version` before borrowing
a byte slice from its own WASM allocator. Its begin and append calls return
used bytes, −1 on invalid event or time, and −2 on insufficient capacity.

## Text entry and controller lifecycle

In the native probe release T to start typing. Type two letters, press
F2 to select all, then type a replacement. The title reports the current
UTF-8 byte count without displaying the text. H and F type normally.
Return ends entry, focus loss cancels it and Escape closes the window.
During preedit, the probe leaves key presses to the IME. The example
keeps a single 1,024-byte field. An invalid or oversized edit reports
rejection and preserves the previous field. A host may split a long
insertion into multiple commits. Each is validated separately.

Call `platform_native.text_input(handle, true)` on the focused window after
draining old focus transitions. SDL allows one owner. Disable the session
when editing ends. Blur and close release it automatically. Use
`platform_native.poll_entry(mut bytes)` for the entire process when accepting
text. It preserves event order across windows. Check `addressed_to` and match
the message entry. Physical events use the normal routed input API. Commit
and Preedit return the UTF-8 byte count in caller storage. Preedit also hands
through SDL start and length in the host's units. Empty preedit clears the
preview. Only use `input.preedit_range` if the driver's units are known.
NeedBytes reports the required size and leaves the event queued.
Retry with more space or call `discard_text(handle)` for that window.
Unavailable means a payload could not be retained. Legacy poll methods skip
text. SDL 2.0.22+ can send extended editing events. IME availability and
composition splitting depend on the host and SDL hints.

On the web use `attachText(field, emit)` from host.js on a dedicated text
input or textarea. The returned function detaches it. The callback receives
`{kind, text, t_ns}` for preedit and commit. Leave editing, selection,
deletion, undo and paste handling to the control. This observer handles
insertions carrying InputEvent.data and composition completion. Text is
outside BSIR v1.0 on both targets. Keep it separate from recorded input.

Call `selection()` on the returned function for a synchronous snapshot
of anchor, caret (both UTF-16 units) and composing. It returns null for a
detached, unfocused, disabled, read-only or hidden field and for an input
that changed to a different type. It does not read the value. Blur, hidden
documents and page hide cancel pending previews. Call the returned function
to detach and clear your own preview on teardown.

The labeled **Selection test** field demonstrates opt-in mapping to UTF-8
bytes. Type `A🐾日B`, then select the two middle characters from right to
left. Expect anchor 8 and caret 1. The sample reads only its own focused
field, up to 256 UTF-16 units, and uses `bs_web_text_range` with two u32
output words. It presents offsets while the DOM owns editing. It clears
the field on blur. See [portable text operations](../../packages/input/README.md#text-selection-and-replacement)
for storage and boundary rules.

Browser controller disconnects, slot replacements and permission loss
clear the previous sample. A replacement emits removal before fresh button
and stick state. Controller IDs are session-local. Same-model swaps that
have no browser disconnect notification can still be indistinguishable.

## Headless runner

With the dependencies above, Node 24, Python Playwright and Chromium, run
`examples/platform-only/check-headless.sh` from the repo root. It unsets
display variables, runs the SDL dummy and virtual controller tests, Blood
check and test, Node sampling, Chromium WASM input and native replay through
a temporary loopback server. Set CHROMIUM to a system Chromium if needed.
Add `--x11` for an isolated Xvfb run with xauth, xvfb-run, xwininfo and
libXtst. It drives the Blood window through text entry, cursor, fullscreen,
key edges, pointer capture, blur, resize and shutdown.

Linux X11 received ordinary typed characters, F2 selection and focus changes. The SDL dummy test injects
multibyte composition and commit events and supplies a focus query.
Chromium received Japanese composition, cancellation and emoji through its
DevTools input API. Composition was simulated. No physical IME or screen reader was tested. Browser gamepads were simulated. Hardware controllers,
system IME candidate windows, Safari, Firefox and Cocoa were not exercised.

## Suspend and resume

After draining events call `platform_native.suspended(handle)` or
`host.suspended()` on the function returned by `attach`. Skip rendering
while suspended and reset accumulated time. Blur releases held input.
Resume input on Focus. Neither adapter restores capture or text entry.
The existing recording format carries focus transitions. It does not encode
OS power state. Handle application shutdown separately from suspension.

The native adapter processes queued SDL application background, foreground
and termination events, and per-window minimize, hide, restore and show.
The framebuffer extent reports zero while paused. Keep polling every live
window. This desktop pump does not perform mobile OS background callbacks.
The SDL dummy test injects the transitions and an unlock failure three times.

The web adapter tracks pagehide/pageshow, freeze/resume and visibility
independently. A resumed canvas measures its current size before the next
frame. If ResizeObserver is absent the fallback observes window resize
and resume, so CSS-only layout changes may need an explicit window resize
event. Check `capabilities(canvas)` for pointer events, pointer capture and
resize observation. Detaching releases held DOM pointer captures. The
Chromium check repeats synthetic lifecycle transitions on one canvas with
ResizeObserver disabled and verifies cleanup with a real mouse press.

## Experimental Windows x64 cross-link

Windows runtime support is **unverified**. The optional Linux check produces
three PE32+ console executables. It uses Blood 0.0.25, Clang 19, Zig 0.14.1,
GNU objdump and file. Obtain the two release archives listed with SHA-256
digests and licenses in [reuse.json](reuse.json). Extract them locally and
point SDL_WIN to the x64 prefix containing include/SDL2 and lib/libSDL2.dll.a.
WGPU_WIN contains include/webgpu and lib/libwgpu_native.dll.a. Use the GNU
archive. Keep Linux WGPU_HOME separate.

```sh
export ZIG=/path/to/zig/zig
export SDL_WIN=/path/to/SDL2-2.32.4/x86_64-w64-mingw32
export WGPU_WIN=/path/to/wgpu-windows-x86_64-gnu-release
examples/platform-only/check-windows.sh
```

Blood emits x86_64-pc-windows-msvc LLVM IR for platform_only.main. The
script explicitly retargets those modules to Windows x64 GNU for MinGW
startup and stack probes. Zig supplies Windows headers, import definitions
and the linker. This experiment checks the resulting binaries and required
imports. It does not validate a native Windows SDK build, ABI behavior,
DLL loading or presentation on Windows. The package declares SDL2 for
Windows consumers with SDL2 headers and matching import libraries. The
Blood entry point calls the host, which uses SDL_SetMainReady instead of
SDL2main. SDL supplies the borrowed HWND and HINSTANCE for the wgpu surface.

To smoke test the window and graphics paths on Windows 10 or 11 x64, put probe.exe and present.exe from
`target/platform-win64` beside `SDL_WIN/bin/SDL2.dll` and
`WGPU_WIN/lib/wgpu_native.dll` in one test directory. Run these in PowerShell.

```powershell
.\probe.exe
.\present.exe
```

In the first window try Space, T, typing, Return, resize, focus switching
and Escape. Check the printed dimensions. The second program is a C
surface probe. Expect a blue window that brightens, closes and reports
120 frames. It times out after 15 seconds. The same C code ran on Linux
with X11, Xvfb, SDL 2.32.4 and Mesa llvmpipe. Reproduce with the Linux
wgpu-native 29.0.1.1 prefix and SDL2 development headers.

```sh
mkdir -p target
clang -std=c23 -Wall -Werror -Ibackends/platform-native -Ibackends/gfx-wgpu \
  -Ivendor/bloodshot/src/linux -I"$WGPU_HOME/include" examples/platform-only/tests/present.c \
  backends/platform-native/window.c -lSDL2 -L"$WGPU_HOME/lib" -lwgpu_native -o target/present
LD_LIBRARY_PATH="$WGPU_HOME/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
  SDL_VIDEODRIVER=x11 xvfb-run -a target/present
```

## Monitor queries, event buffers and delivery delay

Use `platform_native.monitor(handle, -1)` for the current display. Query a
specific SDL monitor by its zero-based index. Read the count again after
a display change. The snapshot includes the current mode and usable desktop
dimensions. Zero usable dimensions or refresh rate mean unavailable.
`host.monitor()` on the browser returns a status and seven words for
`platform.monitor_result` (index, count, width, height, refresh rate, usable
width and height). The baseline Screen API reports index −1 and count zero.
Only the current screen is available. Requesting another screen returns
Unsupported without prompting. Results are Available (1), Unsupported (0),
InvalidIndex (−2) or Failed (−1). Both examples continue without a display
snapshot if a query fails.

To defer delivery, allocate an `input.Queue {}` and a nonempty Event array.
Pass the same storage to `input.enqueue(mut queue, mut slots, event)` and
`input.pop_due(mut queue, slots, now_ns)` throughout the queue lifetime.
Full rejects the push without changing stored events. Drain before retrying
or handle backpressure explicitly. InvalidStorage rejects a change of length.
Keep events in one clock domain. OutOfOrder rejects earlier timestamps even
after a drain. Use a fresh queue to rewind. Read pending and high_water for
the current and peak lengths.

For delivery timing, pass a zeroed u32 histogram to platform.observe_delay
and query platform.delay_ms with a percentile from 1 to 100. Bins span
one millisecond and the last catches larger values. The probes use 251 bins
and report the lower bound of the nearest-rank p95 bin. A future timestamp,
invalid storage or saturated bin rejects the observation. Native timing
runs from SDL's event timestamp to Blood dispatch. Browser timing runs from
the DOM handler to the application frame. Both include scheduling delays
and initial events. They exclude rendering, display scanout and physical
device lag. A software smoke run including fullscreen switches reported
105 ms in Xvfb and 14 ms at the last Chromium status sample. These short,
different workloads cannot establish a hardware latency budget.

## Read-only local files

To inspect a saved BSIR file, choose **Inspect local recording** on the
browser page. The application validates the selected bytes and shows action
counts for channel 1 without changing live counters. It does not upload the
file. The command-line equivalent uses two independently built Blood programs.

```sh
set -o pipefail
examples/platform-only/read-local.sh "$HOME/Downloads" input.bsir | examples/platform-only/proof.sh replay
```

The first command writes only the selected bytes to stdout and caps the file
at 16 MiB. The desktop package needs SDL2 development files for linking even
when no window is opened. The second command also accepts bytes from any
other source. The web probe caps files at 65,536 records plus the 16-byte
header. These limits belong to the examples.

**Native.** Grant `platform_native.AssetFiles` separately from Host. Call
`open_assets(path)` with a trusted directory chosen by the application.
On Opened, keep its AssetRoot on the owning thread and call
`read_asset(root, key, mut dst)` with a relative byte path. Use
`asset_capabilities(root)` to report the grant. The service borrows the
destination for this call. On Ready use exactly the returned byte count.
NeedBytes leaves the destination unchanged. Retry with sufficient space
after checking the size against your budget. Ignore all bytes on Rejected.
A probe with an empty slice and a later read are independent operations.
Keep files stable while loading. Call `close_assets(move root)` once on all
exit paths.

The native adapter allows 32 concurrent roots. On POSIX it pins each root with
a directory descriptor and resolves each component with no-follow openat.
Absolute paths, dot components, empty components, NULs, backslashes, colons,
keys longer than 4096 bytes and components longer than 255 bytes are rejected.
Only regular files are read. Choose a trusted root and trusted parent path.
The service does not isolate hostile mounts, hard links or concurrent changes
to the directory tree. It does not expose write or directory listing calls.
The [source ledger](reuse.json) identifies the exact Bloodshot helpers.
Linux x86-64 was tested. To cross-compile the macOS arm64 file adapter
on Linux, run `ZIG=/path/to/zig examples/platform-only/check-apple-files.sh`
with Zig 0.14.1. This checks default and experimental replacement objects
for open, seek and worker references. The default build needs Darwin
extensions to expose no-follow flags. Without those flags rooted reads
return Unsupported. This check does not exercise Apple filesystems or SDL.

**Windows x64 (experimental, cross-linked only).** The same AssetFiles
entry points use Windows directory handles. The Windows implementation
and test executable were compiled and linked in Linux. The Windows API
behavior has **not** been verified at runtime. See the
[Windows file smoke test](WINDOWS-FILES.md) for mount restrictions,
reparse handling and local reproduction steps.

**Browser.** `readSelected(file, capacity)` accepts a File from the caller
and returns a promise. The application owns the resulting Uint8Array.
The helper never opens paths. Screen and window capabilities do not grant
filesystem access. Successful status values count bytes, including zero.
For either host, `platform.read_result(status, capacity)` translates the
wire value to Ready, NeedBytes or Rejected. Negative codes −1 through −6
mean Failed, InvalidPath, Missing, Denied, Closed and Unsupported. A short
buffer uses −16 minus the required size.

Run `examples/platform-only/check-headless.sh` for source verification,
directory rename, traversal, symlink, FIFO, descriptor lifetime and size
tests plus a Chromium download, file selection and native byte comparison.
The low descriptor limit in the native test checks repeated nested opens.

### Asynchronous byte transport

The application owns the byte budget, staging area and request lifetime.
Only publish the staged bytes after Complete. On failure or cancellation,
discard them and start a fresh request to retry. An application can then
pass the completed slice to an asset loader. Catalog entries, validation,
hashes, decoding and cooked resource lifetime belong above this service.
Neither host fetches a URL or creates a resource handle.

**Native example.** [The command-line reader](tests/read.blood.in) starts a
request, closes the root immediately and polls from Blood. It stages up to
16 MiB and sleeps on Pending. A frame loop can instead poll once per frame.

1. Call `platform_native.begin_read(root, key, limit)` on the main thread.
   Started owns a copy of the key and a duplicate directory handle.
   Rejected creates no request. The same path restrictions as synchronous
   access apply. Eight slots each hold at most 64 KiB of file data, a
   key of at most 4096 UTF-8 bytes and one worker thread. Slot exhaustion returns Failed.
2. Call `poll_read(request, mut dst)` with a nonempty buffer. Poll doesn't
   wait for disk I/O. Consume only the prefix reported by Chunk. The worker
   waits until the application drains that chunk before reading more.
   A size above the limit fails before delivering bytes. The initial file
   length bounds the read. Premature EOF fails. POSIX also rejects detected
   changes in size or modification time, including growth.
3. `cancel_read(request)` discards unread bytes, prevents late delivery and
   preserves an already terminal outcome. Call `close_read(move request)`
   once on **every** Started path, including cancellation and errors. This
   cancels unfinished work and joins the worker, so closing may wait on an
   OS call. Keep all request operations on the main thread.

**Browser example.** `startSelected(file, limit)` accepts an explicit File.
Each pull reads a single slice with FileReader. The application owns the
returned Uint8Array. It can call `request.cancel()` while awaiting a pull.
A concurrent second pull reports Pending. Always close the request.

```js
const request = startSelected(file, byteBudget);
try {
  for (;;) {
    const {status, bytes} = await request.next();
    if (status === 0) { commit(); break; }
    if (status < 0) { discard(status); break; }
    stage(bytes);
  }
} finally {
  request.close();
}
```

The demo uses `readSelected(file, capacity, signal)` to collect these chunks
into one bounded array. A new selection or shutdown aborts the previous
read. The demo obtains a fresh WASM memory view after completion.

For a single chunk, `platform.transfer_result(status, capacity)` maps
positive counts to Chunk, zero to Complete, −7 to Pending, −8 to Cancelled,
−9 to TooLarge and other negative codes to Rejected. Browser pulls have a
65,536-byte capacity. The whole-file helper retains the read_result ABI.

### Resume at an absolute byte offset

Use `platform_native.begin_read_at(root,key,limit,start)` on POSIX or
experimental Windows x64. Browser callers use
`startSelectedAt(file,limit,start)` in the browser. Zero starts an ordinary
stream. Other offsets start a fresh request for the suffix from that byte
through EOF. The limit covers the **whole file**, including any skipped
bytes. The same 64 KiB staging cap, cancellation and cleanup rules apply.
The [Windows worker](WINDOWS-FILES.md) seeks on a private handle. Its
runtime behavior remains unverified. Targets without rooted reads return
Unsupported.

An offset exactly at EOF completes without any chunks. An offset past
EOF returns Rejected with FileError.InvalidOffset (−14), as do negative,
fractional or unsafe integer browser offsets. Check the first poll or
pull for the result. TooLarge wins when the entire file exceeds the budget.

The adapters store no cache and cannot verify skipped data. Keep any
prefix in caller-owned memory, bound it separately and submit it under a
fresh catalog generation before the suffix. Verify the combined length,
digest and EOF before publishing. A valid digest attests to the assembled
bytes, not to the unexamined prefix of the current file. For an example
see [interrupted mesh loads](../platform-cooked/README.md#resume-an-interrupted-mesh).

### Changed files and retries

A POSIX read checks the open descriptor's size and modification time before
reporting success. The stream also checks before publishing each new chunk.
A detected change yields `Rejected {reason: .Changed}` (−12) for both read
APIs. Include Changed when matching FileError exhaustively. Ignore the
entire staged result on rejection. Release the old request before retrying.
Only the application decides whether to retry, how often and under which
budget. The Windows experimental adapter does not provide this check.

A directory entry replaced by rename can still yield a complete, coherent
read of the old file through a retained descriptor. This check does not prove
content identity. Same-size edits with unchanged or coarse timestamps can
escape detection. For consistent asset sets prefer immutable versions and
app-level manifest validation. Avoid simultaneous writes to an open file.

A browser may fail a selected File read without identifying the underlying
cause. Keep that failure generic and obtain a fresh explicit selection if
the user wants to retry. Do not reuse an old File as proof of fresh content.

Run `CHROMIUM=/usr/bin/chromium examples/platform-only/transfer/check.sh`
with Blood 0.0.25, SDL2 development files, Python Playwright and Chromium
on Linux. Omit CHROMIUM for Playwright's bundled browser. The standalone
Blood app pauses after one byte. Its harness updates a temporary fixture,
resumes the reader and compares every output byte after at most one retry.
Cases include an equal-length rewrite, growth, truncation, a buffered final
chunk and atomic replacement. Chromium reads a path-backed File across a
rewrite and then reselects it. Only the test page and host module are
served over loopback. Fixture bytes stay local.

### Bounded step scheduling and live input

Use a separate `platform.pacer(epoch_ns, hz)` per clocked task. For a fixed
simulation rate, call `platform.plan_steps(mut timer, now_ns, budget)` once
per frame with a positive maximum step count. This advances the timer, so
avoid calling `pace` on that same timer in the frame. The application can
sleep for `wait_ns`, render with interpolation fraction `phase / 1e9`, or
defer to a host callback. Replace the timer on resume to ignore paused time.

The batch keeps the most recent deadlines and reports how many earlier
periods it skipped. For each index in `0..batch.count`, use
`platform.step_ns(batch, index)` as the inclusive cutoff for
`input.pop_due` before the update. The first retained step receives overdue
events, including any from skipped periods. Choose a different policy for
simulations that must run every tick. See [the headless chord and disconnect
test](../../backends/headless/replay.blood) for a 400 ms stall at 10 Hz.

Create a FIFO with `input.queue()` and supply the same nonempty array for
each call. Use `enqueue` for strict backpressure. If live input cannot pause,
`enqueue_live` accepts a timestamp for the latest event safe to dispatch.
On Dispatch, process the returned oldest event immediately. The new event
is already queued. Full means the oldest event is still in the future and
the caller retains the new event. InvalidStorage and OutOfOrder also leave
the queued events unchanged. Do not silently drop a release or disconnect.

The browser probe drains its 256-event batch early when full, keeping
presentation on requestAnimationFrame. The early drain count appears next
to the delivery delay. The Chromium test dispatches 513 press/release pairs
within one task and checks four early drains, all edges and the next press.

### Controller inventory, replay and callback timing

See [optional controller feedback](feedback/README.md) for per-device vibration and cancellation.

Call `platform_native.controllers(handle, mut ids)` after draining native
events. A caller-owned array of eight u32 entries covers every controller
opened by the SDL pump. Ready reports the number written. NeedSlots reports
the current required length and leaves the destination untouched. Retry
after resizing. A later snapshot can change. IDs match pad event devices,
including zero. They do not identify a controller across sessions.

In the browser call `host.pollPads()` and then `host.controllers(ids)` on the
attachment returned by `attach`. Supply a Uint32Array. Feed the returned
integer and capacity to `platform.controller_result`, or interpret a
nonnegative count larger than capacity as NeedSlots. Values −2, −3 and −4
denote Unsupported, Denied and Closed. A zero count means no currently
sampled standard pads. Blur clears the browser map. Disconnect, permission
loss and detach invalidate previous samples. Browser slots may be reused.
The SDL snapshot is process-wide and can include devices attached to an
unfocused window. In both hosts keep consuming lifecycle events to clear
held controls on removal and focus loss.

For a random seek, `input.replay_action(data, source, through, id, context,
mut bindings)` validates the entire used BSIR prefix and recomputes one
action through the inclusive nanosecond timestamp. It resets just that
action's latches after successful validation. Use dedicated playback
bindings to avoid modifying live input. Unrelated sources and later events
are excluded. The context is constant for that seek. This is linear in
recording length. Use the headless cursor for incremental playback. The
WASM controls export and Blood test replay tied pad/key presses, disconnect,
release and backwards seeks.

The probe reports two 1 ms histograms. Queue measures the interval between
event timestamp and processing. Loop measures successive active application
callbacks. The final bin includes all intervals at least 250 ms. Native
`platform.observe_frame` and the browser probe reset the timing baseline
after an inactive interval. The native pacer also rebases on focus return.
These values include scheduling delays and omit GPU completion, display
scanout and physical input latency. Refresh information, where available,
comes from the monitor query. The software tests use an SDL virtual pad
and synthetic browser pad samples. No controller hardware was exercised.
